"""Валидатор блиц-партий участников.

Если у игрока меньше 100 блиц-партий на Lichess:
- ему автоматически уходит личное сообщение в Lichess;
- организатору приходит уведомление в Telegram с телефоном и текстом сообщения.

Запускается автоматически при одобрении заявки (см. telegram.handle_update).
"""

import logging
import os

import requests

from backend.db import registrations

MIN_BLITZ_GAMES = 100
LICHESS_URL = "https://lichess.org"
SITE_URL = "https://chess-abay-online-384c3a381705.herokuapp.com/"

MESSAGE_TEXT = (
    "Здравствуйте! Вы зарегистрированы на турнир 6 декабря в 19:40. "
    "До начала турнира нужно сыграть 100 блиц-партий на Lichess. "
    f"Подробности: {SITE_URL}"
)


def fetch_blitz_games(nick: str):
    """Число блиц-партий на Lichess или None, если профиль недоступен."""
    try:
        response = requests.get(f"{LICHESS_URL}/api/user/{nick}", timeout=20)
        if response.status_code != 200:
            return None
        user = response.json()
        return ((user.get("perfs") or {}).get("blitz") or {}).get("games", 0)
    except Exception as error:  # noqa: BLE001
        logging.warning("blitz games fetch failed for %s: %s", nick, error)
        return None


def send_lichess_message(nick: str, text: str) -> bool:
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
        if response.status_code != 200:
            logging.warning(
                "lichess message to %s failed: %s %s",
                nick, response.status_code, response.text[:200],
            )
            return False
        return True
    except Exception as error:  # noqa: BLE001
        logging.error("lichess message to %s error: %s", nick, error)
        return False


def check_and_notify(reg: dict, dry_run: bool = False, force: bool = False) -> dict:
    """Проверить блиц-партии; при <100 отправить сообщение и уведомить админа."""
    from backend import telegram  # локальный импорт: избегаем цикла telegram -> blitz_check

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
        result["action"] = "already_notified"
        return result
    result["action"] = "notify"
    result["message"] = MESSAGE_TEXT
    if dry_run:
        return result
    sent = send_lichess_message(nick, MESSAGE_TEXT)
    result["sent"] = sent
    if sent:
        registrations.set_blitz_notified(reg["id"], registrations.now_iso())
    telegram.notify_admin_blitz(reg, games, MIN_BLITZ_GAMES, MESSAGE_TEXT, sent)
    return result
