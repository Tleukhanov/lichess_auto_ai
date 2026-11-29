"""Telegram-бот для аппрува регистраций.

Без токена/чат-а работает вхолостую (только пишет в лог) — локальная разработка
и деплой без секретов не падают.

Настройка:
- TELEGRAM_BOT_TOKEN — токен от @BotFather
- TELEGRAM_ADMIN_CHAT_ID — твой chat_id (узнать у @userinfobot)
- TELEGRAM_WEBHOOK_SECRET — секрет для заголовка X-Telegram-Bot-Api-Secret-Token
"""

import logging
import os

import requests

from backend.db import registrations

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.environ.get("TELEGRAM_ADMIN_CHAT_ID", "").strip()
WEBHOOK_SECRET = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()

API = f"https://api.telegram.org/bot{TOKEN}"
STATUS_LABELS = {"approve": "approved", "reject": "rejected"}
VERDICT_TEXT = {"approved": "✅ Одобрено", "rejected": "❌ Отклонено"}


def enabled() -> bool:
    return bool(TOKEN and ADMIN_CHAT_ID)


def _summary(reg: dict) -> str:
    lines = [
        "🆕 Новая заявка на турнир",
        f"Имя: {reg.get('name')}",
    ]
    if reg.get("phone"):
        lines.append(f"Телефон: {reg['phone']}")
    if reg.get("birth_year"):
        lines.append(f"Год рождения: {reg['birth_year']}")
    if reg.get("gender"):
        lines.append(f"Пол: {reg['gender']}")
    if reg.get("region"):
        lines.append(f"Регион: {reg['region']}")
    if reg.get("razryad"):
        lines.append(f"Разряд: {reg['razryad']}")
    lines.append(f"Lichess: {reg.get('lichess_nick')}")
    if reg.get("blitz_rating"):
        lines.append(f"Блиц-рейтинг: {reg['blitz_rating']}")
    if reg.get("fide_id"):
        lines.append(f"FIDE ID: {reg['fide_id']}")
    lines.append(f"Заявка #{reg.get('id')}")
    return "\n".join(lines)


def send_approval(reg: dict) -> None:
    """Отправить заявку админу с кнопками Одобрить/Отклонить."""
    if not enabled():
        logging.warning(
            "Telegram не настроен: заявка #%s ждёт аппрува вручную", reg.get("id")
        )
        return
    keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ Одобрить", "callback_data": f"approve:{reg['id']}"},
                {"text": "❌ Отклонить", "callback_data": f"reject:{reg['id']}"},
            ]
        ]
    }
    try:
        requests.post(
            f"{API}/sendMessage",
            json={"chat_id": ADMIN_CHAT_ID, "text": _summary(reg), "reply_markup": keyboard},
            timeout=20,
        ).raise_for_status()
    except Exception as error:  # noqa: BLE001 — аппрув не должен ломать регистрацию
        logging.error("Telegram sendMessage failed: %s", error)


def _answer_callback(callback_id: str, text: str) -> None:
    try:
        requests.post(
            f"{API}/answerCallbackQuery",
            json={"callback_query_id": callback_id, "text": text},
            timeout=20,
        )
    except Exception as error:  # noqa: BLE001
        logging.error("Telegram answerCallbackQuery failed: %s", error)


def _edit_message(chat_id, message_id: int, text: str) -> None:
    try:
        requests.post(
            f"{API}/editMessageReplyMarkup",
            json={"chat_id": chat_id, "message_id": message_id, "reply_markup": {"inline_keyboard": []}},
            timeout=20,
        )
        requests.post(
            f"{API}/editMessageText",
            json={"chat_id": chat_id, "message_id": message_id, "text": text},
            timeout=20,
        )
    except Exception as error:  # noqa: BLE001
        logging.error("Telegram editMessage failed: %s", error)


def handle_update(update: dict) -> None:
    """Обработать callback_query от кнопок аппрува."""
    callback = update.get("callback_query") or {}
    if not callback:
        return
    message = callback.get("message") or {}
    chat = message.get("chat") or {}
    if str(chat.get("id")) != str(ADMIN_CHAT_ID):
        _answer_callback(callback.get("id", ""), "Нет доступа")
        return
    action, _, raw_id = (callback.get("data") or "").partition(":")
    status = STATUS_LABELS.get(action)
    if not status or not raw_id.isdigit():
        _answer_callback(callback.get("id", ""), "Неизвестное действие")
        return
    reg = registrations.set_status(int(raw_id), status)
    verdict = VERDICT_TEXT[status]
    _answer_callback(callback.get("id", ""), verdict)
    if reg:
        original = (message.get("text") or "").split("\n\n")[0]
        _edit_message(
            chat.get("id"),
            message.get("message_id"),
            f"{original}\n\n{verdict}",
        )
    if reg and status == "approved":
        try:
            from backend import blitz_check
            blitz_check.check_and_notify(reg)
        except Exception as error:  # noqa: BLE001 — аппрув не должен падать
            logging.error("blitz check failed: %s", error)


def notify_admin_blitz(reg: dict, games: int, required: int, text: str, sent: bool) -> None:
    """Уведомить админа: у игрока мало блиц-партий."""
    if not enabled():
        logging.warning("Telegram не настроен: блиц-уведомление для %s", reg.get("lichess_nick"))
        return
    lines = [
        "⚠️ Мало блиц-партий",
        f"Игрок: {reg.get('name')}",
        f"Телефон: {reg.get('phone') or '—'}",
        f"Lichess: {reg.get('lichess_nick')}",
        f"Блиц-партий: {games} (нужно {required})",
        f"Сообщение: {text}",
        f"Отправлено в Lichess: {'да' if sent else 'нет'}",
    ]
    try:
        requests.post(
            f"{API}/sendMessage",
            json={"chat_id": ADMIN_CHAT_ID, "text": "\n".join(lines)},
            timeout=20,
        ).raise_for_status()
    except Exception as error:  # noqa: BLE001
        logging.error("Telegram blitz notice failed: %s", error)


def set_webhook(public_url: str) -> None:
    """Зарегистрировать webhook в Telegram (вызывать после деплоя)."""
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан")
    payload = {"url": f"{public_url.rstrip('/')}/telegram/webhook"}
    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET
    response = requests.post(f"{API}/setWebhook", json=payload, timeout=20)
    response.raise_for_status()
    return response.json()
