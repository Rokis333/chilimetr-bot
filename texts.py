# -*- coding: utf-8 -*-
"""Тексты сообщений бота «Чилиметр».

Формулировки — по ТЗ заказчика; менять их без согласования не нужно.
"""

# Приветственное сообщение сообщества (настраивается в ВК:
# Управление → Сообщения → Настройки для бота → Приветственное сообщение).
WELCOME_TEXT = (
    'Нажми "Начать", что бы приступить к игре!\n\n'
    'Команды бота:\n'
    '!Чили'
)

# Ответ бота на кнопку «Начать» (payload {"command": "start"}).
START_TEXT = (
    'Привет! Чилиметр— это бот-линейка для бесед (чатов)\n\n'
    'Раз в час игрок может ввести команду !чили или /чили, чтобы съесть перчик чили 🌶️\n\n'
    '❗ Чтобы начать использовать бота, добавьте его в беседу и выдайте права администратора\n\n'
    'Команды бота:\n'
    '!чили'
)

# Подпись кнопки под ответом на «Начать». Кнопка — open_link на общее мини-приложение ВК
# «Добавить в чат» (app6441755), которое открывает список бесед пользователя
# (так же устроена кнопка у ботов «Пивометр», Keeper, Фреш и других).
INVITE_BUTTON_LABEL = 'Добавить бота в беседу'

# Текст подсказки в снекбаре для старых callback-кнопок (лимит ВК — 90 символов).
INVITE_HINT = 'Нажмите «Пригласить в чат» на странице сообщества — откроется список ваших бесед'

# Если нажали на устаревшую кнопку (например, из старой переписки).
OUTDATED_BUTTON_HINT = 'Кнопка устарела. Отправьте сообщение «Начать» ещё раз.'

# Ответ в личном диалоге сообщества, если команду !чили написали не в беседе.
CHAT_ONLY_TEXT = (
    'Команда !чили работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он начнёт считать перчики.'
)

# То же для пельменей.
PELMENI_CHAT_ONLY_TEXT = (
    'Команда !пельмени работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он начнёт считать пельмени.'
)

# Ответ в личном диалоге сообщества, если !Топ чили написали не в беседе.
TOP_CHAT_ONLY_TEXT = (
    'Команда !Топ чили работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он покажет топ.'
)

PELMENI_TOP_CHAT_ONLY_TEXT = (
    'Команда !Топ пельмени работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он покажет топ.'
)

# Ответ в личном диалоге сообщества, если !Профиль написали не в беседе.
PROFILE_CHAT_ONLY_TEXT = (
    'Команда !Профиль работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он покажет твой профиль.'
)

# Ответ в личном диалоге сообщества, если !общий чили/!общий пельмени написали не в беседе.
GLOBAL_TOP_CHAT_ONLY_TEXT = (
    'Команда !общий чили работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он покажет общий топ.'
)

GLOBAL_TOP_PELMENI_CHAT_ONLY_TEXT = (
    'Команда !общий пельмени работает в беседах. Добавьте бота в беседу и выдайте '
    'ему права администратора — тогда он покажет общий топ.'
)

CHAT_ONLY_TEXTS = {
    'chili': CHAT_ONLY_TEXT,
    'pelmeni': PELMENI_CHAT_ONLY_TEXT,
}

TOP_CHAT_ONLY_TEXTS = {
    'chili': TOP_CHAT_ONLY_TEXT,
    'pelmeni': PELMENI_TOP_CHAT_ONLY_TEXT,
}

GLOBAL_TOP_CHAT_ONLY_TEXTS = {
    'chili': GLOBAL_TOP_CHAT_ONLY_TEXT,
    'pelmeni': GLOBAL_TOP_PELMENI_CHAT_ONLY_TEXT,
}

# Топы: количество мест, медали и названия продуктов.
TOP_LIMIT = 10
_TOP_MEDALS = ('🏆', '🥈', '🥉')

_KIND_TITLES = {'chili': 'чили', 'pelmeni': 'пельменей'}
_KIND_GENITIVE = {'chili': 'чили', 'pelmeni': 'пельменей'}
_KIND_ONE = {'chili': 'чили', 'pelmeni': 'пельменя'}
_KIND_EMOJI = {'chili': '🌶️', 'pelmeni': '🥟'}
_KIND_COMMANDS = {'chili': '!чили', 'pelmeni': '!пельмени'}

# Слова, которые считаются командой «Начать», если payload не пришёл.
START_WORDS = ('начать', 'start', '/start', '!start', '!начать')

# Имя, если не удалось получить имя пользователя через VK API.
FALLBACK_NAME = 'Игрок'


def user_mention(user_id: int, name: str) -> str:
    """Кликабельное упоминание пользователя ВК: [id123|Иван] — ведёт на его страницу."""
    safe_name = str(name).replace('[', '').replace(']', '').replace('|', ' ').strip()
    if not safe_name:
        safe_name = FALLBACK_NAME
    return f'[id{int(user_id)}|{safe_name}]'


def _pelmeni_word(count: int) -> str:
    """Винительный падеж для числа: 1 пельмень, 2 пельменя, 5 пельменей."""
    n = abs(int(count))
    if n % 10 == 1 and n % 100 != 11:
        return 'пельмень'
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return 'пельменя'
    return 'пельменей'


def _eaten_word(kind: str, count: int) -> str:
    if kind == 'pelmeni':
        return _pelmeni_word(count)
    return 'чили'


def eat_success_text(name: str, count: int, total: int, kind: str = 'chili') -> str:
    """Сообщение, когда час прошёл и пользователь «съел» продукт."""
    emoji = _KIND_EMOJI.get(kind, _KIND_EMOJI['chili'])
    word = _eaten_word(kind, count)
    return (
        f'{name}, ты съел {count} {word}. Съедено всего - {total} шт. {emoji}\n'
        'Следующая попытка через 1 час'
    )


def eat_cooldown_text(name: str, time_left: str, total: int, kind: str = 'chili') -> str:
    """Сообщение, когда пользователь пытается есть раньше чем через час."""
    emoji = _KIND_EMOJI.get(kind, _KIND_EMOJI['chili'])
    genitive = _KIND_GENITIVE.get(kind, _KIND_GENITIVE['chili'])
    return (
        f'{name}, ты не можешь съесть столько {genitive} за один раз. '
        f'Повтори через {time_left}\n'
        f'Съедено всего - {total} шт. {emoji}'
    )


def _top_entries_lines(entries: list[tuple[str, int]]) -> list[str]:
    lines: list[str] = []
    for place, (name, total) in enumerate(entries[:TOP_LIMIT], start=1):
        medal = f'{_TOP_MEDALS[place - 1]} ' if place <= len(_TOP_MEDALS) else ''
        lines.append(f'{medal}{place}. {name} - {total} шт.')
    return lines


def _top_text(kind: str, all_time: list[tuple[str, int]],
              week: list[tuple[str, int]], scope: str) -> str:
    title = _KIND_TITLES.get(kind, _KIND_TITLES['chili'])
    one = _KIND_ONE.get(kind, _KIND_ONE['chili'])
    cmd = _KIND_COMMANDS.get(kind, _KIND_COMMANDS['chili'])

    lines = [f'📈 {scope} {title} за всё время:']
    if all_time:
        lines.extend(_top_entries_lines(all_time))
    else:
        lines.append(
            f'Пока пусто — никто ещё не съел ни одного {one}. Напиши {cmd} и стань первым!'
        )
    lines.append('')
    lines.append(f'📈 {scope} {title} за неделю:')
    if week:
        lines.extend(_top_entries_lines(week))
    else:
        lines.append(f'За последние 7 дней никто не съел ни одного {one}. Напиши {cmd}!')
    return '\n'.join(lines)


def top_text(kind: str, all_time: list[tuple[str, int]],
             week: list[tuple[str, int]]) -> str:
    """Сообщение с топом «за всё время» и «за неделю» для продукта kind."""
    return _top_text(kind, all_time, week, 'Топ')


def global_top_text(kind: str, all_time: list[tuple[str, int]],
                    week: list[tuple[str, int]]) -> str:
    """Сообщение с общим топом по всем беседам «за всё время» и «за неделю»."""
    return _top_text(kind, all_time, week, 'Общий топ')


# Разделитель в «Профиле» — 23 дефиса, как в ТЗ.
PROFILE_SEPARATOR = '-' * 23


def profile_text(chili_all: int, pelmeni_all: int,
                 chili_week: int, pelmeni_week: int) -> str:
    """Профиль пользователя: итоги за всё время, за неделю и подсказки команд."""
    chili_emoji = _KIND_EMOJI['chili']
    pelmeni_emoji = _KIND_EMOJI['pelmeni']
    return (
        f'- За всё время ты съел {chili_all} чили {chili_emoji}\n'
        f'- За всё время ты съел {pelmeni_all} пельменей {pelmeni_emoji}\n'
        f'{PROFILE_SEPARATOR}\n'
        f'- За неделю ты съел {chili_week} чили {chili_emoji}\n'
        f'- За неделю ты съел {pelmeni_week} пельменей {pelmeni_emoji}\n'
        '\n'
        'Что бы съесть чили напиши !чили\n'
        'Что бы съесть пельменей напиши !пельмени'
    )
