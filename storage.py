# -*- coding: utf-8 -*-
"""Хранилище «Чилиметра» на SQLite.

Данные лежат в файле (на bothost.ru — в /app/data/chilimetr.sqlite3, чтобы
переживать перезапуски и обновления контейнера). Статистика и таймер
считаются отдельно для каждой пары (беседа, пользователь).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute('PRAGMA journal_mode=WAL')
        self._conn.execute('PRAGMA synchronous=NORMAL')
        self._conn.execute(
            '''
            CREATE TABLE IF NOT EXISTS eaten (
                peer_id  INTEGER NOT NULL,
                user_id  INTEGER NOT NULL,
                total    INTEGER NOT NULL DEFAULT 0,
                last_at  INTEGER,
                PRIMARY KEY (peer_id, user_id)
            )
            '''
        )
        self._conn.execute(
            '''
            CREATE TABLE IF NOT EXISTS users (
                user_id    INTEGER PRIMARY KEY,
                first_name TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            )
            '''
        )
        self._conn.commit()

    # --- статистика по (беседа, пользователь) ---

    def get_progress(self, peer_id: int, user_id: int) -> tuple[int, int | None]:
        """Возвращает (сколько всего съедено в этой беседе, время последней попытки)."""
        row = self._conn.execute(
            'SELECT total, last_at FROM eaten WHERE peer_id = ? AND user_id = ?',
            (int(peer_id), int(user_id)),
        ).fetchone()
        if row is None:
            return 0, None
        return int(row['total']), (None if row['last_at'] is None else int(row['last_at']))

    def apply_eat(self, peer_id: int, user_id: int, amount: int, now: int) -> int:
        """Прибавляет amount чили и запоминает время попытки. Возвращает новый итог."""
        total, _ = self.get_progress(peer_id, user_id)
        new_total = total + int(amount)
        self._conn.execute(
            '''
            INSERT INTO eaten (peer_id, user_id, total, last_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(peer_id, user_id) DO UPDATE SET
                total = excluded.total,
                last_at = excluded.last_at
            ''',
            (int(peer_id), int(user_id), new_total, int(now)),
        )
        self._conn.commit()
        return new_total

    def get_top(self, peer_id: int, limit: int = 10) -> list[tuple[int, int]]:
        """Топ беседы по съеденным чили: [(user_id, total), ...] от большего к меньшему."""
        rows = self._conn.execute(
            'SELECT user_id, total FROM eaten WHERE peer_id = ? AND total > 0 '
            'ORDER BY total DESC, user_id ASC LIMIT ?',
            (int(peer_id), int(limit)),
        ).fetchall()
        return [(int(row['user_id']), int(row['total'])) for row in rows]

    # --- кэш имён пользователей ---

    def get_user(self, user_id: int) -> tuple[str | None, int | None]:
        row = self._conn.execute(
            'SELECT first_name, updated_at FROM users WHERE user_id = ?',
            (int(user_id),),
        ).fetchone()
        if row is None:
            return None, None
        return str(row['first_name']), int(row['updated_at'])

    def get_user_name(self, user_id: int) -> str | None:
        name, _ = self.get_user(user_id)
        return name

    def save_user_name(self, user_id: int, first_name: str, now: int) -> None:
        self._conn.execute(
            '''
            INSERT INTO users (user_id, first_name, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                first_name = excluded.first_name,
                updated_at = excluded.updated_at
            ''',
            (int(user_id), str(first_name), int(now)),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
