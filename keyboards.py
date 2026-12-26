# -*- coding: utf-8 -*-
"""Клавиатуры для сообщений бота «Чилиметр»."""

from __future__ import annotations

import json

from texts import INVITE_BUTTON_LABEL

# Команда для обработчика нажатий (на случай старых callback-кнопок из переписки).
INVITE_COMMAND = 'invite'

# Общее мини-приложение ВК «Добавить в чат». Открывается по ссылке
# https://vk.com/app<APP_ID>_-<group_id> и показывает пользователю список его бесед,
# в которые можно пригласить сообщество. Именно такую кнопку используют боты
# «Пивометр», Keeper, Фреш и другие. В сообществе должно быть включено
# «Разрешать добавлять сообщество в чаты» (Управление → Сообщения → Настройки для бота).
ADD_TO_CHAT_APP_ID = 6441755


def add_to_chat_link(group_id: int) -> str:
    """Ссылка для кнопки «Добавить бота в беседу»: мини-приложение ВК выбора беседы."""
    return f'https://vk.com/app{ADD_TO_CHAT_APP_ID}_-{int(group_id)}'


def invite_keyboard(group_id: int) -> dict:
    """Inline-кнопка «Добавить бота в беседу» на всю ширину сообщения.

    open_link-кнопка в сообщении: ВК открывает мини-приложение «Добавить в чат»,
    которое показывает список бесед пользователя, куда можно пригласить сообщество.
    """
    return {
        'inline': True,
        'buttons': [
            [
                {
                    'action': {
                        'type': 'open_link',
                        'link': add_to_chat_link(group_id),
                        'label': INVITE_BUTTON_LABEL,
                    },
                }
            ]
        ],
    }


def dumps(keyboard: dict) -> str:
    """Сериализует клавиатуру в JSON-строку для параметра keyboard."""
    return json.dumps(keyboard, ensure_ascii=False)
