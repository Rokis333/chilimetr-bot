# -*- coding: utf-8 -*-
"""Чистая игровая логика «Чилиметра» без обращений к сети и БД."""

from __future__ import annotations

import re

from texts import START_WORDS

# !чили, /чили, !Чили, «  /ЧИЛИ  ». Регистр не важен, пробелы по краям допускаются.
CHILI_COMMAND_RE = re.compile(r'^\s*[!/]\s*чили\s*$', re.IGNORECASE)

# !Топ чили, /Топ чили — регистр не важен, пробелы по краям допускаются.
TOP_COMMAND_RE = re.compile(r'^\s*[!/]\s*топ\s+чили\s*$', re.IGNORECASE)

# Винительный падеж: «Повтори через 1 минуту 1 секунду», «через 2 минуты 5 секунд».
_MINUTE_FORMS = ('минуту', 'минуты', 'минут')
_SECOND_FORMS = ('секунду', 'секунды', 'секунд')


def is_chili_command(text: str | None) -> bool:
    """True, если текст — команда !чили или /чили (без учёта регистра)."""
    return bool(text) and CHILI_COMMAND_RE.match(text) is not None


def is_top_command(text: str | None) -> bool:
    """True, если текст — команда !Топ чили или /Топ чили (без учёта регистра)."""
    return bool(text) and TOP_COMMAND_RE.match(text) is not None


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
