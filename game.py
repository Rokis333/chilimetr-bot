# -*- coding: utf-8 -*-
"""Чистая игровая логика «Чилиметра» без обращений к сети и БД."""

from __future__ import annotations

import re

from texts import START_WORDS

# Виды продуктов: статистика и таймеры у каждого свои.
KIND_CHILI = 'chili'
KIND_PELMENI = 'pelmeni'

_EAT_WORDS = {'чили': KIND_CHILI, 'пельмени': KIND_PELMENI}

# !чили, /чили, !пельмени, /пельмени — регистр не важен, пробелы по краям допускаются.
EAT_COMMAND_RE = re.compile(r'^\s*[!/]\s*(чили|пельмени)\s*$', re.IGNORECASE)

# !Топ чили, /Топ пельмени — регистр не важен, пробелы по краям допускаются.
TOP_COMMAND_RE = re.compile(r'^\s*[!/]\s*топ\s+(чили|пельмени)\s*$', re.IGNORECASE)

# !общий чили, /общий пельмени — общий топ по всем беседам.
GLOBAL_TOP_COMMAND_RE = re.compile(r'^\s*[!/]\s*общий\s+(чили|пельмени)\s*$', re.IGNORECASE)

# !Профиль, /Профиль — регистр не важен, пробелы по краям допускаются.
PROFILE_COMMAND_RE = re.compile(r'^\s*[!/]\s*профиль\s*$', re.IGNORECASE)

# Винительный падеж: «Повтори через 1 минуту 1 секунду», «через 2 минуты 5 секунд».
_MINUTE_FORMS = ('минуту', 'минуты', 'минут')
_SECOND_FORMS = ('секунду', 'секунды', 'секунд')


def parse_eat_command(text: str | None) -> str | None:
    """Вид продукта из команды !чили/!пельмени или None."""
    if not text:
        return None
    match = EAT_COMMAND_RE.match(text)
    return _EAT_WORDS.get(match.group(1).lower()) if match else None


def parse_top_command(text: str | None) -> str | None:
    """Вид продукта из команды !Топ чили/!Топ пельмени или None."""
    if not text:
        return None
    match = TOP_COMMAND_RE.match(text)
    return _EAT_WORDS.get(match.group(1).lower()) if match else None


def parse_global_top_command(text: str | None) -> str | None:
    """Вид продукта из команды !общий чили/!общий пельмени или None."""
    if not text:
        return None
    match = GLOBAL_TOP_COMMAND_RE.match(text)
    return _EAT_WORDS.get(match.group(1).lower()) if match else None


def is_chili_command(text: str | None) -> bool:
    """True, если текст — команда !чили или /чили (без учёта регистра)."""
    return parse_eat_command(text) == KIND_CHILI


def is_pelmeni_command(text: str | None) -> bool:
    """True, если текст — команда !пельмени или /пельмени (без учёта регистра)."""
    return parse_eat_command(text) == KIND_PELMENI


def is_top_command(text: str | None) -> bool:
    """True, если текст — команда !Топ чили или !Топ пельмени (без учёта регистра)."""
    return parse_top_command(text) is not None


def is_global_top_command(text: str | None) -> bool:
    """True, если текст — команда !общий чили или !общий пельмени (без учёта регистра)."""
    return parse_global_top_command(text) is not None


def is_profile_command(text: str | None) -> bool:
    """True, если текст — команда !Профиль или /Профиль (без учёта регистра)."""
    if not text:
        return False
    return PROFILE_COMMAND_RE.match(text) is not None


def plural_ru(number: int, forms: tuple[str, str, str]) -> str:
    """Правильная форма слова для числа: 1 минута, 2 минуты, 5 минут."""
    n = abs(int(number))
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


def format_remaining(seconds: int) -> str:
    """Форматирует остаток в «X минут Y секунд» с правильными склонениями."""
    seconds = max(0, int(seconds))
    minutes, secs = divmod(seconds, 60)
    return (
        f'{minutes} {plural_ru(minutes, _MINUTE_FORMS)} '
        f'{secs} {plural_ru(secs, _SECOND_FORMS)}'
    )


def remaining_seconds(last_at: int | None, now: int, cooldown_seconds: int) -> int:
    """Сколько секунд осталось ждать до следующей попытки (0 — можно есть)."""
    if last_at is None:
        return 0
    return max(0, int(last_at) + int(cooldown_seconds) - int(now))


def is_start_command(payload: dict | None, text: str | None) -> bool:
    """True, если пользователь нажал «Начать» или написал start/начать."""
    if isinstance(payload, dict):
        command = str(payload.get('command') or '').strip().lower()
        if command == 'start':
            return True
    return (text or '').strip().lower() in START_WORDS
