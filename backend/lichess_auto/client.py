"""HTTP-клиент Lichess API.

Токен берётся из корневого .env (LICHESS_TOKEN) — один файл на весь проект.
Запуск скриптов — из корня проекта, чтобы load_dotenv нашёл .env.
"""

import os

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://lichess.org"


def get_session() -> requests.Session:
    token = os.environ["LICHESS_TOKEN"]
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {token}"
    return session


def _auth_headers() -> dict:
    """Токен (если задан) поднимает лимиты Lichess API; иначе анонимно."""
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}


def fetch_public_user(username: str) -> dict | None:
    """Публичный профиль Lichess по нику. None, если нет такого."""
    response = requests.get(
        f"{BASE_URL}/api/user/{username}", headers=_auth_headers(), timeout=20
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def is_banned(user: dict | None) -> bool:
    """Lichess-аккаунт забанен/заблокирован (tosViolation или disabled)."""
    if not user:
        return False
    return bool(user.get("tosViolation") or user.get("disabled"))


def fetch_perf_stats(username: str, perf: str = "blitz") -> dict | None:
    """Статистика перфа: stat.count.all (всего) и stat.count.rated (рейтинговые)."""
    response = requests.get(
        f"{BASE_URL}/api/user/{username}/perf/{perf}",
        headers=_auth_headers(),
        timeout=20,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def fetch_swiss_usernames(swiss_id: str) -> set | None:
    """Ники участников Swiss (кто зашёл, включая до старта). None при ошибке."""
    import json

    try:
        response = requests.get(
            f"{BASE_URL}/api/swiss/{swiss_id}/results",
            headers=_auth_headers(),
            timeout=20,
        )
        if response.status_code != 200:
            return None
        names = set()
        for line in response.iter_lines():
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            username = row.get("username")
            if username:
                names.add(username.lower())
        return names
    except Exception:  # noqa: BLE001
        return None
