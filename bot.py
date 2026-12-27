# -*- coding: utf-8 -*-
"""Бот «Чилиметр» для сообщества ВКонтакте.

Запуск:  python bot.py
Переменные окружения: VK_TOKEN, VK_GROUP_ID (обязательные) и необязательные
настройки — см. README.md и .env.example.
"""

from __future__ import annotations

import json
import logging
import os
import random
import signal
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

import requests

from game import (
    KIND_CHILI,
    KIND_PELMENI,
    format_remaining,
    is_profile_command,
    is_start_command,
    parse_eat_command,
    parse_global_top_command,
    parse_top_command,
    remaining_seconds,
)
from keyboards import dumps as keyboard_dumps
from keyboards import invite_keyboard
from storage import Storage
from texts import (
    CHAT_ONLY_TEXTS,
    FALLBACK_NAME,
    GLOBAL_TOP_CHAT_ONLY_TEXTS,
    INVITE_HINT,
    OUTDATED_BUTTON_HINT,
    PROFILE_CHAT_ONLY_TEXT,
    START_TEXT,
    TOP_CHAT_ONLY_TEXTS,
    eat_cooldown_text,
    eat_success_text,
    global_top_text,
    profile_text,
    top_text,
    user_mention,
)
from vk_client import VkApiError, VkClient

logger = logging.getLogger('chilimetr')

BASE_DIR = Path(__file__).resolve().parent

# Ошибки VK API, при которых продолжать опрос бессмысленно (неверный ключ/права).
FATAL_API_CODES = {5, 15, 27}

# Как часто обновлять имя пользователя в кэше (30 дней).
NAME_CACHE_TTL_SECONDS = 30 * 24 * 3600

# В ВК peer_id беседы (чата) = 2 000 000 000 + chat_id. Всё меньше — личный диалог
# (в сообщениях сообществу peer_id равен id пользователя, а не id сообщества).
CHAT_PEER_ID_MIN = 2_000_000_000

# «Топ за неделю» — события за последние 7 суток (скользящее окно).
WEEK_SECONDS = 7 * 24 * 3600


class ConfigError(ValueError):
    """Неверная или неполная конфигурация бота."""


class FatalBotError(RuntimeError):
    """Ошибка, после которой бот не может работать (например, отклонён токен)."""


# --------------------------------------------------------------------------
# Конфигурация
# --------------------------------------------------------------------------


def _read_env_file(path: Path) -> dict[str, str]:
    """Читает простой .env (KEY=VALUE). Ошибки чтения игнорируются."""
    result: dict[str, str] = {}
    if not path.is_file():
        return result
    try:
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except OSError:
        return result
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key:
            result[key] = value
    return result


def _env_get(env: Mapping[str, str], *names: str) -> str:
    for name in names:
        value = env.get(name)
        if value is not None and str(value).strip() != '':
            return str(value).strip()
    return ''


def _env_int(env: Mapping[str, str], name: str, default: int,
             min_value: int, max_value: int) -> int:
    raw = _env_get(env, name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f'{name} должно быть целым числом, получено: {raw!r}') from exc
    if not min_value <= value <= max_value:
        raise ConfigError(f'{name} должно быть в диапазоне {min_value}…{max_value}, получено: {value}')
    return value


@dataclass(frozen=True)
class Config:
    token: str
    group_id: int
    api_version: str = '5.199'
    min_count: int = 1
    max_count: int = 10
    cooldown_seconds: int = 3600
    data_dir: Path = BASE_DIR / 'data'
    db_path: Path = BASE_DIR / 'data' / 'chilimetr.sqlite3'
    poll_wait: int = 25
    log_level: str = 'INFO'
    api_endpoint: Optional[str] = None

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None,
                 base_dir: Path = BASE_DIR) -> 'Config':
        if env is None:
            merged: dict[str, str] = dict(_read_env_file(base_dir / '.env'))
            merged.update({k: str(v) for k, v in os.environ.items() if v is not None})
            env = merged

        # BOT_TOKEN / TOKEN / API_TOKEN — переменные, в которые bothost.ru кладёт
        # токен, указанный в форме создания бота («Токен бота»); для VK-бота туда
        # вставляется ключ доступа сообщества.
        token = _env_get(env, 'VK_TOKEN', 'VK_GROUP_TOKEN', 'VK_ACCESS_TOKEN',
                         'COMMUNITY_TOKEN', 'ACCESS_TOKEN',
                         'BOT_TOKEN', 'TOKEN', 'API_TOKEN')
        if not token:
            raise ConfigError(
                'Не задан ключ доступа сообщества. Укажите переменную окружения VK_TOKEN '
                '(Управление → Дополнительно → Работа с API → Ключи доступа).'
            )

        raw_group = _env_get(env, 'VK_GROUP_ID', 'GROUP_ID', 'VK_GROUP')
        if not raw_group:
            raise ConfigError(
                'Не задан ID сообщества. Укажите переменную окружения VK_GROUP_ID '
                '(числовой ID сообщества, например 123456789).'
            )
        try:
            group_id = int(raw_group)
            if group_id <= 0:
                raise ValueError
        except ValueError as exc:
            raise ConfigError(
                f'VK_GROUP_ID должен быть положительным числом, получено: {raw_group!r}'
            ) from exc

        min_count = _env_int(env, 'CHILIMETR_MIN_COUNT', 1, 1, 1_000_000)
        max_count = _env_int(env, 'CHILIMETR_MAX_COUNT', 10, 1, 1_000_000)
        if max_count < min_count:
            raise ConfigError(
                f'CHILIMETR_MAX_COUNT ({max_count}) не может быть меньше CHILIMETR_MIN_COUNT ({min_count})'
            )
        cooldown_seconds = _env_int(env, 'CHILIMETR_COOLDOWN_SECONDS', 3600, 1, 30 * 24 * 3600)
        poll_wait = _env_int(env, 'VK_LONG_POLL_WAIT', 25, 1, 90)

        env_data_dir = _env_get(env, 'DATA_DIR')
        if env_data_dir:
            data_dir = Path(env_data_dir)
        elif Path('/app/data').is_dir():
            data_dir = Path('/app/data')
        else:
            data_dir = base_dir / 'data'

        env_db_path = _env_get(env, 'CHILIMETR_DB_PATH', 'DATABASE_PATH', 'DB_PATH')
        db_path = Path(env_db_path) if env_db_path else data_dir / 'chilimetr.sqlite3'

        api_version = _env_get(env, 'VK_API_VERSION') or '5.199'
        log_level = (_env_get(env, 'LOG_LEVEL') or 'INFO').upper()
        api_endpoint = _env_get(env, 'VK_API_ENDPOINT') or None

        return cls(
            token=token,
            group_id=group_id,
            api_version=api_version,
            min_count=min_count,
            max_count=max_count,
            cooldown_seconds=cooldown_seconds,
            data_dir=data_dir,
            db_path=db_path,
            poll_wait=poll_wait,
            log_level=log_level,
            api_endpoint=api_endpoint,
        )


# --------------------------------------------------------------------------
# Вспомогательные функции
# --------------------------------------------------------------------------


def parse_payload(raw: Any) -> dict:
    """payload из события ВК может прийти строкой JSON или уже словарём."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}
    return {}


def _to_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------
# Логика бота
# --------------------------------------------------------------------------


class ChilimetrBot:
    def __init__(self, vk: Any, storage: Storage, config: Config,
                 clock: Callable[[], float] = time.time, rng: Any = None):
        self.vk = vk
        self.storage = storage
        self.config = config
        self.clock = clock
        self.rng = rng if rng is not None else random.Random()

    # --- диспетчер событий ---

    def handle_update(self, update: dict) -> None:
        """Обрабатывает одно событие из Bots Long Poll."""
        if not isinstance(update, dict):
            return
        event_type = update.get('type')
        obj = update.get('object')
        if event_type == 'message_new':
            self.handle_message_new(obj if isinstance(obj, dict) else {})
        elif event_type == 'message_event':
            self.handle_message_event(obj if isinstance(obj, dict) else {})
        else:
            logger.debug('Пропускаю событие типа %s', event_type)

    def handle_message_new(self, obj: dict) -> None:
        # Для API 5.103+ объект имеет вид {"message": {...}, "client_info": {...}},
        # для старых версий — сразу сообщение.
        message = obj.get('message') if isinstance(obj.get('message'), dict) else obj
        if not isinstance(message, dict):
            return
        from_id = _to_int(message.get('from_id'))
        peer_id = _to_int(message.get('peer_id'))
        if from_id <= 0 or peer_id <= 0:
            # Сообщения от других сообществ/ботов и служебные — игнорируем.
            return
        if message.get('out'):
            return
        text = message.get('text') or ''
        payload = parse_payload(message.get('payload'))

        if peer_id == self.config.group_id or peer_id < CHAT_PEER_ID_MIN:
            self._handle_dialog(peer_id, text, payload)
        else:
            self._handle_chat_message(peer_id, from_id, text)

    def handle_message_event(self, obj: dict) -> None:
        """Нажатие callback-кнопки (например, «Добавить бота в беседу»)."""
        event_id = obj.get('event_id')
        user_id = _to_int(obj.get('user_id'))
        peer_id = _to_int(obj.get('peer_id'))
        if not event_id or user_id <= 0 or peer_id <= 0:
            return
        payload = parse_payload(obj.get('payload'))
        command = str(payload.get('command') or '').strip().lower()
        if command == 'invite':
            event_data = {'type': 'show_snackbar', 'text': INVITE_HINT}
        else:
            event_data = {'type': 'show_snackbar', 'text': OUTDATED_BUTTON_HINT}
        try:
            self.vk.send_message_event_answer(
                event_id=str(event_id),
                user_id=user_id,
                peer_id=peer_id,
                event_data=json.dumps(event_data, ensure_ascii=False),
            )
        except (VkApiError, requests.RequestException) as exc:
            logger.warning('Не удалось ответить на нажатие кнопки: %s', exc)

    # --- личный диалог с сообществом ---

    def _invite_keyboard_json(self) -> str:
        return keyboard_dumps(invite_keyboard(self.config.group_id))

    def _handle_dialog(self, peer_id: int, text: str, payload: dict) -> None:
        if is_start_command(payload, text):
            self.send_start(peer_id)
            return
        top_kind = parse_top_command(text)
        if top_kind is not None:
            # Топ считается по беседе — в личном диалоге подсказываем и даём кнопку.
            self._send_message(peer_id, TOP_CHAT_ONLY_TEXTS[top_kind],
                               keyboard=self._invite_keyboard_json())
            return
        global_kind = parse_global_top_command(text)
        if global_kind is not None:
            # Общий топ тоже показываем только в беседе — подсказываем и даём кнопку.
            self._send_message(peer_id, GLOBAL_TOP_CHAT_ONLY_TEXTS[global_kind],
                               keyboard=self._invite_keyboard_json())
            return
        if is_profile_command(text):
            # Профиль тоже считается по беседе — подсказываем и даём кнопку.
            self._send_message(peer_id, PROFILE_CHAT_ONLY_TEXT,
                               keyboard=self._invite_keyboard_json())
            return
        kind = parse_eat_command(text)
        if kind is not None:
            # Команда игровая и работает в беседах — подсказываем и даём кнопку.
            self._send_message(peer_id, CHAT_ONLY_TEXTS[kind],
                               keyboard=self._invite_keyboard_json())
            return
        # Любое другое сообщение в диалоге — показываем приветствие с кнопкой.
        self.send_start(peer_id)

    def send_start(self, peer_id: int) -> None:
        self._send_message(peer_id, START_TEXT, keyboard=self._invite_keyboard_json())

    # --- беседы (чаты) ---

    def _handle_chat_message(self, peer_id: int, user_id: int, text: str) -> None:
        if is_profile_command(text):
            self.send_profile(peer_id, user_id)
            return
        global_kind = parse_global_top_command(text)
        if global_kind is not None:
            self.send_global_top(peer_id, global_kind)
            return
        top_kind = parse_top_command(text)
        if top_kind is not None:
            self.send_top(peer_id, top_kind)
            return
        kind = parse_eat_command(text)
        if kind is None:
            return
        now = int(self.clock())
        name = user_mention(user_id, self._display_name(user_id, now))
        total, last_at = self.storage.get_progress(peer_id, user_id, kind)
        left = remaining_seconds(last_at, now, self.config.cooldown_seconds)
        if left > 0:
            reply = eat_cooldown_text(name, format_remaining(left), total, kind)
            self._send_message(peer_id, reply)
            return

        count = self.rng.randint(self.config.min_count, self.config.max_count)
        new_total = self.storage.apply_eat(peer_id, user_id, count, now, kind)
        reply = eat_success_text(name, count, new_total, kind)
        self._send_message(peer_id, reply)

    def send_top(self, peer_id: int, kind: str = KIND_CHILI) -> None:
        """Отправляет в беседу топ-10 за всё время и за неделю для продукта kind."""
        now = int(self.clock())
        all_time_rows = self.storage.get_top(peer_id, limit=10, kind=kind)
        week_rows = self.storage.get_top(peer_id, limit=10, kind=kind,
                                          since=now - WEEK_SECONDS)
        names: dict[int, str] = {}
        for uid, _ in list(all_time_rows) + list(week_rows):
            if uid not in names:
                names[uid] = user_mention(uid, self._display_name(uid, now))
        all_time = [(names[uid], total) for uid, total in all_time_rows]
        week = [(names[uid], total) for uid, total in week_rows]
        self._send_message(peer_id, top_text(kind, all_time, week))

    def send_global_top(self, peer_id: int, kind: str = KIND_CHILI) -> None:
        """Отправляет в беседу общий топ-10 по всем беседам за всё время и за неделю."""
        now = int(self.clock())
        all_time_rows = self.storage.get_global_top(limit=10, kind=kind)
        week_rows = self.storage.get_global_top(limit=10, kind=kind,
                                                  since=now - WEEK_SECONDS)
        names: dict[int, str] = {}
        for uid, _ in list(all_time_rows) + list(week_rows):
            if uid not in names:
                names[uid] = user_mention(uid, self._display_name(uid, now))
        all_time = [(names[uid], total) for uid, total in all_time_rows]
        week = [(names[uid], total) for uid, total in week_rows]
        self._send_message(peer_id, global_top_text(kind, all_time, week))

    def send_profile(self, peer_id: int, user_id: int) -> None:
        """Отправляет в беседу профиль пользователя: за всё время и за неделю."""
        now = int(self.clock())
        chili_total, _ = self.storage.get_progress(peer_id, user_id, KIND_CHILI)
        pelmeni_total, _ = self.storage.get_progress(peer_id, user_id, KIND_PELMENI)
        since = now - WEEK_SECONDS
        chili_week = self.storage.get_user_week_total(peer_id, user_id, KIND_CHILI, since)
        pelmeni_week = self.storage.get_user_week_total(peer_id, user_id, KIND_PELMENI, since)
        self._send_message(
            peer_id,
            profile_text(chili_total, pelmeni_total, chili_week, pelmeni_week),
        )

    def _display_name(self, user_id: int, now: int) -> str:
        cached_name, updated_at = self.storage.get_user(user_id)
        if cached_name and updated_at is not None and now - updated_at < NAME_CACHE_TTL_SECONDS:
            return cached_name
        name = ''
        try:
            name = self.vk.get_user_first_name(user_id)
        except (VkApiError, requests.RequestException) as exc:
            logger.warning('users.get не сработал для id=%s: %s', user_id, exc)
        if name:
            try:
                self.storage.save_user_name(user_id, name, now)
            except Exception:  # noqa: BLE001 — кэш имени не должен ронять игру
                logger.exception('Не удалось сохранить имя пользователя id=%s', user_id)
            return name
        return cached_name or FALLBACK_NAME

    # --- отправка ---

    def _send_message(self, peer_id: int, text: str, keyboard: Optional[str] = None) -> bool:
        try:
            self.vk.send_message(peer_id=peer_id, message=text, keyboard=keyboard)
            return True
        except (VkApiError, requests.RequestException) as exc:
            logger.error('Не удалось отправить сообщение в peer_id=%s: %s', peer_id, exc)
            return False

    # --- цикл Bots Long Poll ---

    def run_polling(self, stop_event: Optional[threading.Event] = None,
                    wait: Optional[int] = None) -> None:
        wait = int(wait if wait is not None else self.config.poll_wait)
        group_id = self.config.group_id
        server: Optional[str] = None
        key: Optional[str] = None
        ts: Optional[str] = None
        delay = 1.0

        while not (stop_event is not None and stop_event.is_set()):
            try:
                if server is None or key is None or ts is None:
                    server, key, ts = self.vk.get_long_poll_server(group_id)
                    logger.info('Long Poll: сессия получена (ts=%s)', ts)
                data = self.vk.poll_long_poll(server, key, ts, wait=wait)
            except VkApiError as exc:
                if exc.code in FATAL_API_CODES:
                    raise FatalBotError(
                        f'VK API отклонил ключ доступа ({exc}). Проверьте VK_TOKEN и права ключа: '
                        '«Сообщения сообщества» и «Управление сообществом».'
                    ) from exc
                logger.error('Ошибка VK API при опросе Long Poll: %s. Повтор через %.0f с', exc, delay)
                self._pause(stop_event, delay)
                delay = min(delay * 2, 30.0)
                continue
            except requests.RequestException as exc:
                logger.warning('Сетевая ошибка Long Poll: %s. Повтор через %.0f с', exc, delay)
                self._pause(stop_event, delay)
                delay = min(delay * 2, 30.0)
                continue

            delay = 1.0
            failed = data.get('failed')
            if failed:
                logger.warning('Long Poll вернул failed=%s', failed)
                if failed == 1 and data.get('ts'):
                    ts = str(data['ts'])
                else:
                    # failed=2 (ключ устарел) и failed=3 (данные утеряны) — новая сессия.
                    server = key = ts = None
                continue

            if data.get('ts'):
                ts = str(data['ts'])
            updates = data.get('updates') or []
            for update in updates:
                try:
                    self.handle_update(update)
                except Exception:  # noqa: BLE001 — одно событие не должно ронять цикл
                    logger.exception(
                        'Необработанная ошибка при обработке события %s',
                        update.get('type') if isinstance(update, dict) else type(update),
                    )

    @staticmethod
    def _pause(stop_event: Optional[threading.Event], seconds: float) -> None:
        if stop_event is not None:
            stop_event.wait(seconds)
        else:
            time.sleep(seconds)


# --------------------------------------------------------------------------
# Точка входа
# --------------------------------------------------------------------------


def setup_logging(level_name: str) -> None:
    level = getattr(logging, str(level_name).upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        stream=sys.stdout,
        force=True,
    )


def main(argv: Optional[list[str]] = None) -> int:
    try:
        config = Config.from_env()
    except ConfigError as exc:
        print(f'[Чилиметр] Ошибка конфигурации: {exc}', file=sys.stderr)
        return 2

    setup_logging(config.log_level)
    logger.info('Запуск бота «Чилиметр»: сообщество %s, API v%s', config.group_id, config.api_version)
    logger.info('База данных: %s', config.db_path)
    logger.info(
        'Правила: случайно %d–%d чили за попытку, кулдаун %d с; '
        'статистика и таймер — отдельно для каждой беседы',
        config.min_count, config.max_count, config.cooldown_seconds,
    )

    storage = Storage(config.db_path)
    vk = VkClient(
        token=config.token,
        api_version=config.api_version,
        endpoint=config.api_endpoint,
    )
    bot = ChilimetrBot(vk, storage, config)

    stop_event = threading.Event()

    def _handle_signal(signum, _frame) -> None:
        logger.info('Получен сигнал %s — завершаю работу', signum)
        stop_event.set()

    for sig_name in ('SIGINT', 'SIGTERM'):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle_signal)
            except (ValueError, OSError):
                pass

    try:
        bot.run_polling(stop_event=stop_event)
    except FatalBotError as exc:
        logger.error('%s', exc)
        return 1
    except KeyboardInterrupt:
        logger.info('Остановлено пользователем')
    finally:
        storage.close()
    logger.info('Бот остановлен')
    return 0


if __name__ == '__main__':
    sys.exit(main())
