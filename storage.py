# -*- coding: utf-8 -*-
"""Хранилище «Чилиметра» на SQLite.

Данные лежат в файле (на bothost.ru — в /app/data/chilimetr.sqlite3, чтобы
переживать перезапуски и обновления контейнера). Статистика и таймер
считаются отдельно для каждой пары (беседа, пользователь).
"""

from __future__ import annotations

import base64
import sqlite3
import time
from pathlib import Path

# Резервные копии: снимок при старте и не чаще раза в час, храним последние N.
BACKUP_KEEP = 30
BACKUP_INTERVAL_SECONDS = 3600


class Storage:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._restore_from_b64()
        self._backup_dir = self.db_path.parent / 'backups'
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._last_backup_at = time.time()
        self.make_backup()

    def _restore_from_b64(self) -> None:
        """Если файла БД ещё нет, но рядом лежит <имя>.b64 — распаковывает снимок."""
        if self.db_path.exists():
            return
        src = self.db_path.with_name(self.db_path.name + '.b64')
        if not src.is_file():
            return
        try:
            data = base64.b64decode(src.read_bytes())
        except (OSError, ValueError):
            return
        if not data:
            return
        tmp = self.db_path.with_name(self.db_path.name + '.restore')
        try:
            tmp.write_bytes(data)
            tmp.replace(self.db_path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass

    def _init_schema(self) -> None:
        # Без WAL: после каждого коммита все данные в одном файле chilimetr.sqlite3 —
        # его можно копировать и переносить без -wal/-shm.
        self._conn.execute('PRAGMA journal_mode=DELETE')
        self._conn.execute('PRAGMA synchronous=FULL')
        self._conn.execute('PRAGMA busy_timeout=5000')
        self._migrate_eaten_table()
        self._conn.execute(
            '''
            CREATE TABLE IF NOT EXISTS eats (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                peer_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                kind    TEXT NOT NULL,
                amount  INTEGER NOT NULL,
                at      INTEGER NOT NULL
            )
            '''
        )
        self._conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_eats_peer_kind_at ON eats (peer_id, kind, at)'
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

    def _migrate_eaten_table(self) -> None:
        """Создаёт eaten с видом продукта; старую таблицу без kind переносит как чили."""
        row = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'eaten'"
        ).fetchone()
        create_sql = '''
            CREATE TABLE eaten (
                peer_id  INTEGER NOT NULL,
                user_id  INTEGER NOT NULL,
                kind     TEXT NOT NULL DEFAULT 'chili',
                total    INTEGER NOT NULL DEFAULT 0,
                last_at  INTEGER,
                PRIMARY KEY (peer_id, user_id, kind)
            )
        '''
        if row is None:
            self._conn.execute(create_sql)
            return
        columns = [str(col['name']) for col in self._conn.execute('PRAGMA table_info(eaten)')]
        if 'kind' in columns:
            return
        self._conn.execute('ALTER TABLE eaten RENAME TO eaten_legacy')
        self._conn.execute(create_sql)
        self._conn.execute(
            '''
            INSERT INTO eaten (peer_id, user_id, kind, total, last_at)
            SELECT peer_id, user_id, 'chili', total, last_at FROM eaten_legacy
            '''
        )
        self._conn.execute('DROP TABLE eaten_legacy')

    # --- статистика по (беседа, пользователь) ---

    def get_progress(self, peer_id: int, user_id: int,
                     kind: str = 'chili') -> tuple[int, int | None]:
        """Возвращает (сколько всего съедено в этой беседе, время последней попытки)."""
        row = self._conn.execute(
            'SELECT total, last_at FROM eaten WHERE peer_id = ? AND user_id = ? AND kind = ?',
            (int(peer_id), int(user_id), str(kind)),
        ).fetchone()
        if row is None:
            return 0, None
        return int(row['total']), (None if row['last_at'] is None else int(row['last_at']))

    def apply_eat(self, peer_id: int, user_id: int, amount: int, now: int,
                  kind: str = 'chili') -> int:
        """Прибавляет amount продукта kind, пишет событие и время попытки. Возвращает новый итог."""
        total, _ = self.get_progress(peer_id, user_id, kind)
        new_total = total + int(amount)
        self._conn.execute(
            '''
            INSERT INTO eaten (peer_id, user_id, kind, total, last_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(peer_id, user_id, kind) DO UPDATE SET
                total = excluded.total,
                last_at = excluded.last_at
            ''',
            (int(peer_id), int(user_id), str(kind), new_total, int(now)),
        )
        self._conn.execute(
            'INSERT INTO eats (peer_id, user_id, kind, amount, at) VALUES (?, ?, ?, ?, ?)',
            (int(peer_id), int(user_id), str(kind), int(amount), int(now)),
        )
        self._conn.commit()
        self._maybe_backup(now)
        return new_total

    def get_top(self, peer_id: int, limit: int = 10, kind: str = 'chili',
                since: int | None = None) -> list[tuple[int, int]]:
        """Топ беседы: [(user_id, total), ...] от большего к меньшему.

        since=None — за всё время (таблица eaten); since=<timestamp> — сумма
        событий из eats с at >= since (например, за последнюю неделю).
        """
        if since is None:
            rows = self._conn.execute(
                'SELECT user_id, total FROM eaten '
                'WHERE peer_id = ? AND kind = ? AND total > 0 '
                'ORDER BY total DESC, user_id ASC LIMIT ?',
                (int(peer_id), str(kind), int(limit)),
            ).fetchall()
        else:
            rows = self._conn.execute(
                'SELECT user_id, SUM(amount) AS total FROM eats '
                'WHERE peer_id = ? AND kind = ? AND at >= ? '
                'GROUP BY user_id HAVING SUM(amount) > 0 '
                'ORDER BY total DESC, user_id ASC LIMIT ?',
                (int(peer_id), str(kind), int(since), int(limit)),
            ).fetchall()
        return [(int(row['user_id']), int(row['total'])) for row in rows]

    def get_global_top(self, limit: int = 10, kind: str = 'chili',
                       since: int | None = None) -> list[tuple[int, int]]:
        """Общий топ по всем беседам: [(user_id, total), ...] от большего к меньшему.

        since=None — за всё время (сумма eaten по всем беседам); since=<timestamp> —
        сумма событий из eats с at >= since (например, за последнюю неделю).
        """
        if since is None:
            rows = self._conn.execute(
                'SELECT user_id, SUM(total) AS total FROM eaten '
                'WHERE kind = ? AND total > 0 '
                'GROUP BY user_id HAVING SUM(total) > 0 '
                'ORDER BY total DESC, user_id ASC LIMIT ?',
                (str(kind), int(limit)),
            ).fetchall()
        else:
            rows = self._conn.execute(
                'SELECT user_id, SUM(amount) AS total FROM eats '
                'WHERE kind = ? AND at >= ? '
                'GROUP BY user_id HAVING SUM(amount) > 0 '
                'ORDER BY total DESC, user_id ASC LIMIT ?',
                (str(kind), int(since), int(limit)),
            ).fetchall()
        return [(int(row['user_id']), int(row['total'])) for row in rows]

    def get_user_week_total(self, peer_id: int, user_id: int, kind: str,
                            since: int) -> int:
        """Сколько продукта kind пользователь съел в беседе начиная с since."""
        row = self._conn.execute(
            'SELECT COALESCE(SUM(amount), 0) AS total FROM eats '
            'WHERE peer_id = ? AND user_id = ? AND kind = ? AND at >= ?',
            (int(peer_id), int(user_id), str(kind), int(since)),
        ).fetchone()
        return int(row['total']) if row is not None else 0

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

    # --- резервные копии ---

    def make_backup(self) -> Path | None:
        """Делает согласованный снимок БД в data/backups/ и удаляет старые снимки."""
        try:
            self._backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime('%Y%m%d-%H%M%S')
            dest_path = self._backup_dir / f'{self.db_path.stem}-{stamp}.sqlite3'
            suffix = 1
            while dest_path.exists():
                suffix += 1
                dest_path = self._backup_dir / f'{self.db_path.stem}-{stamp}-{suffix}.sqlite3'
            dest = sqlite3.connect(str(dest_path))
            try:
                self._conn.backup(dest)
            finally:
                dest.close()
            backups = sorted(self._backup_dir.glob(f'{self.db_path.stem}-*.sqlite3'))
            for old in backups[:-BACKUP_KEEP]:
                try:
                    old.unlink()
                except OSError:
                    pass
            return dest_path
        except (sqlite3.Error, OSError):
            return None

    def _maybe_backup(self, now: float) -> None:
        if float(now) - self._last_backup_at >= BACKUP_INTERVAL_SECONDS:
            if self.make_backup() is not None:
                self._last_backup_at = float(now)

    def close(self) -> None:
        self._conn.close()
