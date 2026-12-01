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


def fetch_public_user(username: str) -> dict | None:
    """Публичный профиль Lichess по нику (без токена). None, если нет такого."""
    response = requests.get(f"{BASE_URL}/api/user/{username}", timeout=20)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def fetch_perf_stats(username: str, perf: str = "blitz") -> dict | None:
    """Статистика перфа: stat.count.all (всего) и stat.count.rated (рейтинговые)."""
    response = requests.get(f"{BASE_URL}/api/user/{username}/perf/{perf}", timeout=20)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()
