"""Синхронизация allowList Swiss-турнира с одобренными заявками.

Вызывается после одобрения/отклонения заявки: список допущенных в Lichess
Swiss всегда совпадает с нашим списком approved.
"""

import os
from datetime import datetime, timedelta, timezone

import requests

from backend.db import registrations
from backend.lichess_auto.client import BASE_URL
from backend.tournament_config import ACTIVE_TOURNAMENT

ASTANA = timezone(timedelta(hours=5))


def _clock_seconds(value: str) -> tuple:
    try:
        minutes, increment = value.split("+")
        return int(minutes) * 60, int(increment)
    except Exception:  # noqa: BLE001
        return 300, 0


def _starts_at_ms() -> int:
    date = ACTIVE_TOURNAMENT.get("date") or "2026-12-06"
    time_value = ACTIVE_TOURNAMENT.get("time") or "00:00"
    moment = datetime.strptime(f"{date} {time_value}", "%Y-%m-%d %H:%M").replace(tzinfo=ASTANA)
    return int(moment.timestamp() * 1000)


def sync_allowlist() -> dict:
    """Отправить текущий состав approved в conditions.allowList Swiss."""
    swiss_id = ACTIVE_TOURNAMENT.get("lichess_id")
    if not swiss_id:
        return {"ok": False, "reason": "no lichess_id"}
    nicks = [
        row["lichess_nick"]
        for row in registrations.list_by_status(
            "approved", tournament_id=ACTIVE_TOURNAMENT.get("id")
        )
        if row.get("lichess_nick")
    ]
    # Lichess не принимает пустой allowList как «закрытый состав»: пока нет
    # одобренных заявок, держим в списке аккаунт-организатор. Первое одобрение
    # заменит его реальными участниками.
    if not nicks:
        nicks = [os.environ.get("LICHESS_USERNAME", "").strip() or "tleukhanov_bot"]
    limit, increment = _clock_seconds(ACTIVE_TOURNAMENT.get("time_control") or "5+0")
    data = {
        "name": ACTIVE_TOURNAMENT.get("name") or "Турнир",
        "clock.limit": limit,
        "clock.increment": increment,
        "nbRounds": int(ACTIVE_TOURNAMENT.get("rounds") or 11),
        "startsAt": _starts_at_ms(),
        "rated": "true",
        "conditions.nbRatedGame.nb": 100,
        "conditions.allowList": ",".join(nicks),
    }
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    try:
        response = requests.post(
            f"{BASE_URL}/api/swiss/{swiss_id}/edit",
            headers={"Authorization": f"Bearer {token}"},
            data=data,
            timeout=60,
        )
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "reason": str(error)}
    return {
        "ok": response.status_code == 200,
        "status": response.status_code,
        "count": len(nicks),
        "detail": response.text[:200],
    }
