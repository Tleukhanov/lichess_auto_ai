"""Регистрации на турнир: Postgres в проде, SQLite локально.

DATABASE_URL (postgres://... или postgresql://...) -> psycopg.
Пусто или sqlite:// -> локальный файл registrations.db (для разработки).

Одна маленькая таблица, отдельно от аналитического federation.db: аналитика
читается из закоммиченного снапшота, а регистрации обязаны переживать рестарты
Heroku, поэтому живут в Postgres.
"""

import os
import sqlite3
from datetime import datetime, timezone

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "registrations.db")
PH = "%s" if USE_PG else "?"

COLUMNS = (
    "id, tournament_id, name, birth_year, gender, region, razryad, "
    "phone, fide_id, lichess_nick, blitz_rating, blitz_games, status, created_at, blitz_notified_at"
)

_initialized = False


class DuplicateRegistration(Exception):
    """Ник уже зарегистрирован на этот турнир."""


def _pg_url() -> str:
    if DATABASE_URL.startswith("postgres://"):
        return "postgresql://" + DATABASE_URL[len("postgres://"):]
    return DATABASE_URL


def _connect():
    if USE_PG:
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(_pg_url(), row_factory=dict_row)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn, name: str, ddl: str) -> None:
    """Добавить колонку в существующую таблицу (миграция старой БД)."""
    if USE_PG:
        row = conn.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'tournament_registrations' AND column_name = %s",
            (name,),
        ).fetchone()
        exists = row is not None
    else:
        exists = any(
            row[1] == name
            for row in conn.execute("PRAGMA table_info(tournament_registrations)")
        )
    if not exists:
        conn.execute(f"ALTER TABLE tournament_registrations ADD COLUMN {name} {ddl}")


def init(force: bool = False) -> None:
    global _initialized
    if _initialized and not force:
        return
    conn = _connect()
    try:
        if USE_PG:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tournament_registrations (
                    id SERIAL PRIMARY KEY,
                    tournament_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    birth_year INTEGER,
                    gender TEXT,
                    region TEXT,
                    razryad TEXT,
                    phone TEXT,
                    fide_id TEXT,
                    lichess_nick TEXT NOT NULL,
                    blitz_rating INTEGER,
                    blitz_games INTEGER,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    blitz_notified_at TEXT,
                    UNIQUE (tournament_id, lichess_nick)
                )
                """
            )
        else:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tournament_registrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tournament_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    birth_year INTEGER,
                    gender TEXT,
                    region TEXT,
                    razryad TEXT,
                    phone TEXT,
                    fide_id TEXT,
                    lichess_nick TEXT NOT NULL,
                    blitz_rating INTEGER,
                    blitz_games INTEGER,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    blitz_notified_at TEXT,
                    UNIQUE (tournament_id, lichess_nick)
                )
                """
            )
        _ensure_column(conn, "phone", "TEXT")
        _ensure_column(conn, "blitz_notified_at", "TEXT")
        _ensure_column(conn, "blitz_games", "INTEGER")
        conn.commit()
        _initialized = True
    finally:
        conn.close()


def create(data: dict) -> dict:
    """Вставить заявку. Бросает DuplicateRegistration при дубле ника."""
    init()
    columns = [
        "tournament_id", "name", "birth_year", "gender", "region", "razryad",
        "phone", "fide_id", "lichess_nick", "blitz_rating", "blitz_games",
        "status", "created_at",
    ]
    values = [data.get(column) for column in columns]
    sql = (
        f"INSERT INTO tournament_registrations ({', '.join(columns)}) "
        f"VALUES ({', '.join([PH] * len(columns))})"
    )
    conn = _connect()
    try:
        if USE_PG:
            row = conn.execute(sql + f" RETURNING {COLUMNS}", values).fetchone()
        else:
            cursor = conn.execute(sql, values)
            row = conn.execute(
                f"SELECT {COLUMNS} FROM tournament_registrations WHERE id = {PH}",
                (cursor.lastrowid,),
            ).fetchone()
        conn.commit()
    except Exception as error:  # noqa: BLE001 — различаем дубль по тексту
        conn.rollback()
        text = str(error).lower()
        if "unique" in text or "duplicate" in text:
            raise DuplicateRegistration(data.get("lichess_nick")) from error
        raise
    finally:
        conn.close()
    return dict(row)


def reopen_rejected(reg_id: int, data: dict) -> dict | None:
    """Переоткрыть отклонённую заявку: обновить данные и вернуть в pending."""
    init()
    conn = _connect()
    try:
        conn.execute(
            f"""UPDATE tournament_registrations SET
                name={PH}, birth_year={PH}, gender={PH}, region={PH}, razryad={PH},
                phone={PH}, fide_id={PH}, lichess_nick={PH}, blitz_rating={PH},
                blitz_games={PH}, status='pending', blitz_notified_at=NULL
                WHERE id={PH} AND status='rejected'""",
            (
                data.get("name"), data.get("birth_year"), data.get("gender"),
                data.get("region"), data.get("razryad"), data.get("phone"),
                data.get("fide_id"), data.get("lichess_nick"),
                data.get("blitz_rating"), data.get("blitz_games"), reg_id,
            ),
        )
        conn.commit()
        row = conn.execute(
            f"SELECT {COLUMNS} FROM tournament_registrations WHERE id = {PH}", (reg_id,)
        ).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def list_by_status(status: str, tournament_id: str | None = None) -> list:
    init()
    conn = _connect()
    try:
        sql = f"SELECT {COLUMNS} FROM tournament_registrations WHERE status = {PH}"
        params = [status]
        if tournament_id:
            sql += f" AND tournament_id = {PH}"
            params.append(tournament_id)
        sql += " ORDER BY id"
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in rows]


def search_all(query: str) -> list:
    """Поиск по имени/нику среди всех заявок (для ручной админ-проверки)."""
    init()
    conn = _connect()
    pattern = f"%{query.strip().lower()}%"
    try:
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM tournament_registrations "
            f"WHERE lower(name) LIKE {PH} OR lower(lichess_nick) LIKE {PH} "
            "ORDER BY id DESC",
            (pattern, pattern),
        ).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in rows]


def get(reg_id: int) -> dict | None:
    init()
    conn = _connect()
    try:
        row = conn.execute(
            f"SELECT {COLUMNS} FROM tournament_registrations WHERE id = {PH}", (reg_id,)
        ).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def get_by_nick(
    nick: str,
    tournament_id: str | None = None,
    status: str | None = None,
) -> dict | None:
    """Последняя заявка по нику Lichess (без учёта регистра).

    tournament_id/status сужают выборку: стартовый список одного турнира
    не должен видеть заявки прошлых турниров.
    """
    init()
    conn = _connect()
    try:
        sql = (
            f"SELECT {COLUMNS} FROM tournament_registrations "
            f"WHERE lower(lichess_nick) = lower({PH})"
        )
        params = [nick]
        if tournament_id:
            sql += f" AND tournament_id = {PH}"
            params.append(tournament_id)
        if status:
            sql += f" AND status = {PH}"
            params.append(status)
        sql += " ORDER BY id DESC LIMIT 1"
        row = conn.execute(sql, params).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def set_status(reg_id: int, status: str) -> dict | None:
    init()
    conn = _connect()
    try:
        conn.execute(
            f"UPDATE tournament_registrations SET status = {PH} WHERE id = {PH}",
            (status, reg_id),
        )
        conn.commit()
        row = conn.execute(
            f"SELECT {COLUMNS} FROM tournament_registrations WHERE id = {PH}", (reg_id,)
        ).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def set_blitz_notified(reg_id: int, when: str) -> None:
    init()
    conn = _connect()
    try:
        conn.execute(
            f"UPDATE tournament_registrations SET blitz_notified_at = {PH} WHERE id = {PH}",
            (when, reg_id),
        )
        conn.commit()
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
