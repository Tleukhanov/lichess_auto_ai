"""Веб-API федерации: JSON поверх federation.db + раздача фронта.

Те же функции, что считает аналитика (month_top, тиры) — фронт их рисует.
Запуск из корня проекта:  python -m backend.webapi  (http://127.0.0.1:8001)
"""

import json
import logging
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import Body, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import telegram
from backend.db import registrations
from backend.db.analytics import month_top
from backend.lichess_auto.client import (
    fetch_perf_stats,
    fetch_public_user,
    fetch_swiss_usernames,
    is_banned,
)
from backend.tournament_config import ACTIVE_TOURNAMENT

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "db", "federation.db"
)
FRONTEND_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend"
)

app = FastAPI(title="Federation Board")


@app.middleware("http")
async def cache_headers(request, call_next):
    """HTML не кэшируем, JS/CSS ревалидируем — чтобы обновления доходили сразу."""
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/index.html"):
        response.headers["Cache-Control"] = "no-store"
    elif path.endswith((".js", ".css")):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


_swiss_cache = {"id": None, "at": 0.0, "names": None}


def _swiss_joined(swiss_id):
    """Кто из участников уже зашёл в Lichess Swiss (кэш 60 секунд)."""
    if not swiss_id:
        return None
    now = time.time()
    if _swiss_cache["id"] == swiss_id and now - _swiss_cache["at"] < 60:
        return _swiss_cache["names"]
    names = fetch_swiss_usernames(swiss_id)
    _swiss_cache.update({"id": swiss_id, "at": now, "names": names})
    return names


@app.get("/api/month")
def api_month(year: int = 0, month: int = 0):
    """Топ месяца: rapid/blitz/bullet/overall. По умолчанию текущий месяц."""
    now = datetime.now(timezone.utc)
    board = month_top(_db(), year or now.year, month or now.month)
    return board


@app.get("/api/activity")
def api_activity():
    """Тиры активности всех участников."""
    conn = _db()
    rows = conn.execute(
        "SELECT nick, rapid, blitz, bullet, is_active, activity_pct, activity_tier "
        "FROM members ORDER BY activity_pct DESC"
    ).fetchall()
    conn.close()
    return [
        {
            "nick": row["nick"],
            "rapid": row["rapid"],
            "blitz": row["blitz"],
            "bullet": row["bullet"],
            "is_active": bool(row["is_active"]),
            "activity_pct": row["activity_pct"],
            "tier": row["activity_tier"],
        }
        for row in rows
    ]


@app.get("/api/tournaments")
def api_tournaments(limit: int = 20, past: bool = False):
    """Будущие (по умолчанию) или прошедшие (?past=true — для кнопки-раскрывалки).

    Закреплённый («рекомендую») — первым среди будущих. Фильтр в Python:
    starts_at лежит в двух форматах (ISO и миллисы), SQL их не сравнит.
    """
    from datetime import datetime, timedelta, timezone

    from backend.db.analytics import _parse_moment

    conn = _db()
    try:
        conn.execute("SELECT is_need FROM tournaments LIMIT 1")
        need_column = "COALESCE(is_need, 0)"
    except sqlite3.OperationalError:
        need_column = "0"  # старая БД без флага — считаем все обычными
    try:
        conn.execute("SELECT kind FROM tournaments LIMIT 1")
        kind_column = "COALESCE(kind, 'arena')"
    except sqlite3.OperationalError:
        kind_column = "'arena'"  # старая БД без типа — считаем аренами
    rows = conn.execute(
        "SELECT id, name, variant, clock_time, clock_inc, starts_at, nb_players, "
        f"({need_column}) AS need, ({kind_column}) AS kind FROM tournaments"
    ).fetchall()
    now = datetime.now(timezone.utc)
    picked = []
    for tournament in rows:
        moment = _parse_moment(tournament["starts_at"])
        if moment is None:
            continue
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        is_future = moment >= now - timedelta(hours=4)
        if past and is_future:
            continue
        if not past and not is_future:
            continue
        # Прошедшие турниры без соперников (тестовые/пустые) не показываем.
        if past and (tournament["nb_players"] or 0) < 2:
            continue
        picked.append((moment, tournament))
    # Сортировка по реальному времени (ISO и миллисы несравнимы строкой).
    if past:
        picked.sort(key=lambda item: item[0], reverse=True)
    else:
        picked.sort(key=lambda item: (not item[1]["need"], item[0]))
    tournaments = [tournament for _, tournament in picked[:limit]]
    result = []
    for tournament in tournaments:
        top = conn.execute(
            "SELECT nick, rank, score FROM results WHERE tournament_id=? ORDER BY rank LIMIT 3",
            (tournament["id"],),
        ).fetchall()
        result.append(
            {
                "id": tournament["id"],
                "name": tournament["name"],
                "variant": tournament["variant"],
                "clock": (
                    f"{tournament['clock_time'] if tournament['clock_time'] is not None else '?'}"
                    f"+{tournament['clock_inc'] if tournament['clock_inc'] is not None else '?'}"
                ),
                "starts_at": tournament["starts_at"],
                "nb_players": tournament["nb_players"],
                "is_need": bool(tournament["need"]),
                "link": (
                    f"https://lichess.org/swiss/{tournament['id']}"
                    if tournament["kind"] == "swiss"
                    else f"https://lichess.org/tournament/{tournament['id']}"
                ),
                "top": [
                    {"nick": row["nick"], "rank": row["rank"], "score": row["score"]}
                    for row in top
                ],
            }
        )
    conn.close()
    return result


# --- Регистрация на турнир ---

try:
    registrations.init()
except Exception as error:  # noqa: BLE001 — сайт должен подняться и без БД
    logging.warning("registrations init failed: %s", error)


class RegistrationIn(BaseModel):
    name: str
    birth_year: int | None = None
    gender: str | None = None
    region: str
    phone: str = ""
    razryad: str
    fide_id: str | None = None
    lichess_nick: str


ALLOWED_RAZRYADS = ("б/р", "3 разряд", "2 разряд", "1 разряд", "КМС")


FIDE_TITLE_SCORE = {"gm": 100, "im": 95, "fm": 90, "cm": 85, "acm": 80, "afm": 80}


def razryad_score(value) -> int:
    """Вес разряда/титула: больше — сильнее. Неизвестное — ниже известных."""
    if not value:
        return 0
    text = str(value).lower().replace(" ", "").replace(".", "").replace("-", "").strip()
    if not text:
        return 0
    if text in FIDE_TITLE_SCORE:
        return FIDE_TITLE_SCORE[text]
    if "мсмк" in text:
        return 75
    if "кмс" in text:
        return 65
    if text in ("мс", "ms"):
        return 70
    if text.startswith(("iii", "3")):
        return 50
    if text.startswith(("ii", "2")):
        return 55
    if text.startswith(("i", "1")):
        return 60
    if text in ("б/р", "бр", "безразряда"):
        return 10
    return 20


def startlist_sort_key(item: dict):
    """Приоритет стартового списка: рейтинг ↓, разряд ↓, имя по алфавиту ↑."""
    return (
        -(item.get("blitz_rating") or 0),
        -razryad_score(item.get("razryad")),
        (item.get("name") or "").lower(),
    )


@app.get("/api/tournament")
def api_tournament():
    """Активный турнир, на который идёт регистрация."""
    return ACTIVE_TOURNAMENT


@app.post("/api/registrations")
def api_create_registration(payload: RegistrationIn):
    """Принять заявку, подтянуть блиц с Lichess, отправить аппрув в Telegram."""
    if not ACTIVE_TOURNAMENT.get("registration_open", True):
        raise HTTPException(status_code=403, detail="Регистрация на турнир закрыта")
    name = (payload.name or "").strip()
    nick = (payload.lichess_nick or "").strip()
    if not name or not nick:
        raise HTTPException(status_code=400, detail="Имя и Lichess-ник обязательны")
    if payload.region not in ACTIVE_TOURNAMENT["federations"]:
        raise HTTPException(status_code=400, detail="Неверный регион")
    if payload.birth_year is not None and not (1900 <= payload.birth_year <= datetime.now(timezone.utc).year):
        raise HTTPException(status_code=400, detail="Некорректный год рождения")
    phone = (payload.phone or "").strip()
    if len(re.sub(r"\D", "", phone)) < 10:
        raise HTTPException(status_code=400, detail="Укажите корректный номер телефона")
    razryad = (payload.razryad or "").strip()
    if razryad not in ALLOWED_RAZRYADS:
        raise HTTPException(status_code=400, detail="Выберите разряд")
    try:
        user = fetch_public_user(nick)
    except Exception as error:  # noqa: BLE001 — 429/сеть не должны давать 500
        logging.warning("Lichess user fetch failed for %s: %s", nick, error)
        raise HTTPException(
            status_code=503,
            detail="Lichess временно недоступен. Попробуйте отправить заявку через минуту.",
        )
    if user is None:
        raise HTTPException(status_code=400, detail="Lichess-аккаунт не найден")
    if is_banned(user):
        raise HTTPException(
            status_code=400,
            detail=(
                "Аккаунт Lichess заблокирован за нарушение правил. "
                "Заявка не может быть принята."
            ),
        )
    canonical = user.get("id") or nick
    perfs = user.get("perfs") or {}
    blitz = (perfs.get("blitz") or {}).get("rating")
    try:
        perf_stats = fetch_perf_stats(nick, "blitz") or {}
    except Exception as error:  # noqa: BLE001 — фолбэк на perfs.blitz.games
        logging.warning("Lichess perf fetch failed for %s: %s", nick, error)
        perf_stats = {}
    perf_count = (perf_stats.get("stat") or {}).get("count") or {}
    blitz_games = perf_count.get("all")
    if not blitz_games:
        blitz_games = (perf_stats.get("perf") or {}).get("nb")
    if not blitz_games:
        blitz_games = (perfs.get("blitz") or {}).get("games", 0)
    if blitz_games < 100:
        raise HTTPException(
            status_code=400,
            detail=(
                "Отказано. Причина: у вас нет 100 партий в режиме блиц (п. 10.2). "
                "Для участия нужно сыграть 100 блиц-партий на Lichess и отправить заявку снова."
            ),
        )
    data = {
        "tournament_id": ACTIVE_TOURNAMENT["id"],
        "name": name,
        "birth_year": payload.birth_year,
        "gender": payload.gender,
        "region": payload.region,
        "razryad": razryad,
        "phone": phone,
        "fide_id": payload.fide_id,
        "lichess_nick": canonical,
        "blitz_rating": blitz,
        "blitz_games": blitz_games,
        "status": "pending",
        "created_at": registrations.now_iso(),
    }
    try:
        reg = registrations.create(data)
    except registrations.DuplicateRegistration:
        existing = registrations.get_by_nick(
            canonical, tournament_id=ACTIVE_TOURNAMENT.get("id")
        )
        if existing and existing.get("status") == "rejected":
            reg = registrations.reopen_rejected(existing["id"], data)
        else:
            reg = None
    if not reg:
        raise HTTPException(status_code=409, detail="Этот Lichess-ник уже зарегистрирован")
    telegram.send_approval(reg)
    return {"ok": True, "id": reg["id"], "status": reg["status"]}


@app.get("/api/registrations")
def api_registrations():
    """Одобренные участники — стартовый список. FIDE ID наружу не отдаём."""
    items = registrations.list_by_status(
        "approved", tournament_id=ACTIVE_TOURNAMENT.get("id")
    )
    joined = _swiss_joined(ACTIVE_TOURNAMENT.get("lichess_id"))
    current_year = datetime.now(timezone.utc).year
    for item in items:
        item["age"] = (current_year - item["birth_year"]) if item.get("birth_year") else None
        item.pop("fide_id", None)
        item.pop("phone", None)
        item["joined_lichess"] = (
            (item.get("lichess_nick") or "").lower() in joined
            if joined is not None else None
        )
    items.sort(key=startlist_sort_key)
    return items


@app.get("/api/players/{nick}")
def api_player(nick: str):
    """Карточка игрока: Lichess-профиль + клубные рейтинги + заявка."""
    conn = _db()
    row = conn.execute(
        "SELECT nick, rapid, blitz, bullet FROM members WHERE lower(nick) = lower(?)",
        (nick,),
    ).fetchone()
    conn.close()
    member = dict(row) if row else None
    # Наружу — только одобренные заявки. Pending/rejected не светим.
    # Берём последнюю одобренную: после старта нового турнира карточки
    # участников прошлого турнира (архив/итоги) остаются заполненными.
    registration = registrations.get_by_nick(nick, status="approved")
    if registration:
        registration.pop("fide_id", None)
        registration.pop("phone", None)
    try:
        user = fetch_public_user(nick)
    except Exception as error:  # noqa: BLE001 — Lichess 429 не должен ронять карточку
        logging.warning("Lichess user fetch failed for %s: %s", nick, error)
        user = None
    if user is None and member is None and not registration:
        raise HTTPException(status_code=404, detail="Игрок не найден")
    perfs = (user or {}).get("perfs") or {}
    canonical = (
        (user or {}).get("id")
        or (member or {}).get("nick")
        or (registration or {}).get("lichess_nick")
        or nick
    )
    tournament_result = None
    conn = _db()
    row = None
    swiss_id = ACTIVE_TOURNAMENT.get("lichess_id")
    if swiss_id:
        row = conn.execute(
            "SELECT rank, score, rating_after, raw FROM results "
            "WHERE tournament_id = ? AND lower(nick) = lower(?)",
            (swiss_id, nick),
        ).fetchone()
    if row is None:
        # Активный турнир ещё без результатов — показываем последний результат
        # игрока из архива (например, Swiss от 6 декабря).
        row = conn.execute(
            "SELECT rank, score, rating_after, raw FROM results "
            "WHERE lower(nick) = lower(?) ORDER BY rowid DESC LIMIT 1",
            (nick,),
        ).fetchone()
    conn.close()
    if row:
        try:
            raw = json.loads(row["raw"]) if row["raw"] else {}
        except (ValueError, TypeError):
            raw = {}
        tournament_result = {
            "rank": row["rank"],
            "points": row["score"],
            "performance": raw.get("performance"),
            "tie_break": raw.get("tieBreak"),
            "rating": raw.get("rating") or row["rating_after"],
        }
    return {
        "nick": canonical,
        "lichess_url": f"https://lichess.org/@/{canonical}",
        "perfs": {
            "blitz": (perfs.get("blitz") or {}).get("rating"),
            "rapid": (perfs.get("rapid") or {}).get("rating"),
            "bullet": (perfs.get("bullet") or {}).get("rating"),
        },
        "member": member,
        "registration": registration,
        "tournament_result": tournament_result,
    }


@app.get("/api/_admin/search-registrations")
def api_admin_search_registrations(
    q: str,
    x_admin_token: str | None = Header(default=None),
):
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    if not token or x_admin_token != token:
        raise HTTPException(status_code=403, detail="forbidden")
    return registrations.search_all(q)


@app.post("/api/_admin/reject-registration")
def api_admin_reject_registration(
    nick: str,
    x_admin_token: str | None = Header(default=None),
):
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    if not token or x_admin_token != token:
        raise HTTPException(status_code=403, detail="forbidden")
    reg = registrations.get_by_nick(
        nick, tournament_id=ACTIVE_TOURNAMENT.get("id")
    )
    if not reg:
        raise HTTPException(status_code=404, detail="registration not found")
    updated = registrations.set_status(reg["id"], "rejected")
    from backend import swiss_sync

    sync = swiss_sync.sync_allowlist()
    return {"registration": updated, "sync": sync}


@app.post("/telegram/webhook")
def api_telegram_webhook(
    update: dict = Body(...),
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    """Webhook Telegram: кнопки Одобрить/Отклонить."""
    if telegram.WEBHOOK_SECRET and x_telegram_bot_api_secret_token != telegram.WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="forbidden")
    telegram.handle_update(update)
    return {"ok": True}


if os.path.isdir(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


@app.get("/api/docs", include_in_schema=False)
def api_index():
    return {"endpoints": ["/api/month", "/api/activity", "/api/tournaments"]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)
