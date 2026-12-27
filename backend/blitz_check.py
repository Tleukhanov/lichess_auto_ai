"""Валидатор блиц-партий участников.

Если у игрока меньше 100 блиц-партий на Lichess — организатору в Telegram
уходит запрос с кнопками «Отправить в Lichess / Не отправлять». Сообщение
игроку уходит только после подтверждения организатора.

Запускается автоматически при одобрении заявки (см. telegram.handle_update).
"""

import logging
import os

import requests

from backend.db import registrations
from backend.tournament_config import ACTIVE_TOURNAMENT

MIN_BLITZ_GAMES = 100
LICHESS_URL = "https://lichess.org"
SITE_URL = "https://chess-abay-online-384c3a381705.herokuapp.com/"

_MONTHS_GEN = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)


def _tournament_when() -> str:
    """Дата активного турнира по-русски: «на турнир 30 декабря в 19:30»."""
    date_text = ACTIVE_TOURNAMENT.get("date") or ""
    time_text = ACTIVE_TOURNAMENT.get("time") or ""
    try:
        _, month, day = (int(part) for part in date_text.split("-"))
        when = f"на турнир {day} {_MONTHS_GEN[month - 1]}"
        if time_text:
            when += f" в {time_text}"
        return when
    except (ValueError, IndexError):
        return "на ближайший турнир"


MESSAGE_TEXT = (
    f"Здравствуйте! Вы зарегистрированы {_tournament_when()}.\n\n"
    "Согласно положению о турнире (п. 10.2), к турниру допускаются только те, "
    "кто сыграл 100 партий в режиме блиц.\n\n"
    "Пожалуйста, сыграйте 100 блиц-партий на Lichess до начала турнира.\n\n"
    f"Подробности: {SITE_URL}"
)


def _lichess_headers() -> dict:
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}


def fetch_blitz_games(nick: str):
    """Всего блиц-партий (рейтинговые + casual) или None, если профиль недоступен."""
    try:
        response = requests.get(
            f"{LICHESS_URL}/api/user/{nick}/perf/blitz",
            headers=_lichess_headers(),
            timeout=20,
        )
        if response.status_code == 200:
            data = response.json()
            count = (data.get("stat") or {}).get("count") or {}
            games = count.get("all")
            if not games:
                games = (data.get("perf") or {}).get("nb")
            return games or 0
        if response.status_code == 404:
            return None
    except Exception as error:  # noqa: BLE001
        logging.warning("blitz perf fetch failed for %s: %s", nick, error)
    # фолбэк: рейтинговые партии из профиля
    try:
        response = requests.get(
            f"{LICHESS_URL}/api/user/{nick}",
            headers=_lichess_headers(),
            timeout=20,
        )
        if response.status_code != 200:
            return None
        user = response.json()
        return ((user.get("perfs") or {}).get("blitz") or {}).get("games", 0)
    except Exception as error:  # noqa: BLE001
        logging.warning("blitz games fetch failed for %s: %s", nick, error)
        return None


def send_lichess_message(nick: str, text: str) -> bool:
    """Отправить личное сообщение в Lichess.

    При 429 НЕ ретраим: у Lichess лимит ~20 сообщений новым адресатам за 24 часа,
    и повторные попытки только расходуют его.
    """
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    if not token:
        logging.warning("LICHESS_TOKEN не задан — сообщение %s не отправлено", nick)
        return False
    try:
        response = requests.post(
            f"{LICHESS_URL}/inbox/{nick}",
            headers={"Authorization": f"Bearer {token}"},
            data={"text": text},
            timeout=30,
        )
    except Exception as error:  # noqa: BLE001
        logging.error("lichess message to %s error: %s", nick, error)
        return False
    if response.status_code == 200:
        return True
    if response.status_code == 429:
        logging.warning(
            "lichess rate limit for %s — лимит сообщений исчерпан, повторите позже", nick
        )
        return False
    logging.warning(
        "lichess message to %s failed: %s %s",
        nick, response.status_code, response.text[:200],
    )
    return False


def _rejection_text(games) -> str:
    if games is not None and games < MIN_BLITZ_GAMES:
        return (
            "Ваша заявка на турнир отклонена.\n\n"
            f"Причина: у вас меньше {MIN_BLITZ_GAMES} блиц-партий ({games}/{MIN_BLITZ_GAMES}). "
            "Для участия нужно сыграть 100 блиц-партий на Lichess.\n\n"
            f"Подробности: {SITE_URL}"
        )
    return "Ваша заявка на турнир отклонена."


def rejection_text(reg: dict) -> str:
    return _rejection_text(reg.get("blitz_games"))


def send_rejection_message(reg: dict) -> bool:
    """Отправить игроку в Lichess причину отказа."""
    return send_lichess_message(reg.get("lichess_nick"), _rejection_text(reg.get("blitz_games")))


def request_admin_approval(reg: dict, force: bool = False) -> dict:
    """При <100 блиц-партий отправить админу запрос с кнопками (не в Lichess)."""
    from backend import telegram  # локально: избегаем цикла telegram -> blitz_check

    nick = reg.get("lichess_nick")
    games = fetch_blitz_games(nick)
    result = {
        "id": reg.get("id"),
        "name": reg.get("name"),
        "nick": nick,
        "games": games,
    }
    if games is None:
        result["action"] = "error"
        return result
    if games >= MIN_BLITZ_GAMES:
        result["action"] = "ok"
        return result
    if reg.get("blitz_notified_at") and not force:
        result["action"] = "already_requested"
        return result
    telegram.send_blitz_approval_request(reg, games, MIN_BLITZ_GAMES, MESSAGE_TEXT)
    registrations.set_blitz_notified(reg["id"], registrations.now_iso())
    result["action"] = "requested"
    return result
