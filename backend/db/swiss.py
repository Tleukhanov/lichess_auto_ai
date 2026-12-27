"""Импорт Swiss-турнира Lichess в federation.db (tournaments + results).

Запуск после турнира:  python -m backend.db.swiss
Затем закоммитить backend/db/federation.db и запушить — сайт подхватит.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.db.members import init_db
from backend.lichess_auto.client import BASE_URL, get_session
from backend.tournament_config import ACTIVE_TOURNAMENT


def sync_swiss(session, swiss_id: str, conn) -> int:
    """Импортировать Swiss в tournaments/results. Возвращает число строк."""
    response = session.get(f"{BASE_URL}/api/swiss/{swiss_id}", timeout=30)
    response.raise_for_status()
    info = response.json()
    clock = info.get("clock") or {}
    results_response = session.get(f"{BASE_URL}/api/swiss/{swiss_id}/results", timeout=60)
    results_response.raise_for_status()

    rows = []
    for line in results_response.iter_lines():
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("username"):
            rows.append(row)

    conn.execute(
        """
        INSERT INTO tournaments (id, name, variant, kind, clock_time, clock_inc, starts_at, finishes_at, nb_players)
        VALUES (?, ?, ?, 'swiss', ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name, kind='swiss', nb_players=excluded.nb_players,
            starts_at=excluded.starts_at
        """,
        (
            swiss_id,
            info.get("name") or "Swiss",
            info.get("variant") or "standard",
            (clock.get("limit") or 0) // 60,
            clock.get("increment") or 0,
            info.get("startsAt"),
            None,
            len(rows),
        ),
    )
    for row in rows:
        conn.execute(
            """
            INSERT INTO results (tournament_id, nick, rank, score, nb_games, rating_after, raw)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(tournament_id, nick) DO UPDATE SET
                rank=excluded.rank, score=excluded.score,
                rating_after=excluded.rating_after, raw=excluded.raw
            """,
            (
                swiss_id,
                row.get("username"),
                row.get("rank"),
                row.get("points"),
                row.get("games") or None,
                row.get("rating"),
                json.dumps(row, ensure_ascii=False),
            ),
        )
    conn.commit()
    return len(rows)


def main() -> None:
    swiss_id = ACTIVE_TOURNAMENT.get("lichess_id")
    if not swiss_id:
        print("Нет lichess_id в tournament_config")
        return
    session = get_session()
    conn = init_db()
    count = sync_swiss(session, swiss_id, conn)
    print(f"Swiss {swiss_id}: импортировано результатов: {count}")
    conn.close()


if __name__ == "__main__":
    main()
