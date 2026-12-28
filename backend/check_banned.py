"""Проверка одобренных заявок на забаненные аккаунты Lichess.

Lichess отдаёт в профиле флаги tosViolation и disabled. Скрипт проходит по
одобренным участникам активного турнира и (с флагом --apply) переводит
забаненные заявки в rejected и синхронизирует allowList Swiss.

Запуск из корня проекта:
    python -m backend.check_banned              # только показать
    python -m backend.check_banned --apply      # исключить и обновить allowList
    python -m backend.check_banned --apply --no-sync
"""

import argparse
import json
import sys

from backend.db import registrations
from backend.lichess_auto.client import fetch_public_user, is_banned
from backend.tournament_config import ACTIVE_TOURNAMENT


def run_check(
    apply: bool = False,
    tournament_id: str | None = None,
    sync: bool = True,
) -> dict:
    """Проверить approved-заявки турнира. Возвращает отчёт."""
    tournament_id = tournament_id or ACTIVE_TOURNAMENT.get("id")
    rows = registrations.list_by_status("approved", tournament_id=tournament_id)
    banned = []
    missing = []
    errors = []
    rejected = 0
    for row in rows:
        nick = row.get("lichess_nick")
        if not nick:
            continue
        try:
            user = fetch_public_user(nick)
        except Exception as error:  # noqa: BLE001 — 429/сеть не должны ронять отчёт
            errors.append({"id": row.get("id"), "nick": nick, "error": str(error)})
            continue
        if user is None:
            missing.append({"id": row.get("id"), "name": row.get("name"), "nick": nick})
            continue
        if is_banned(user):
            item = {
                "id": row.get("id"),
                "name": row.get("name"),
                "nick": nick,
                "tosViolation": bool(user.get("tosViolation")),
                "disabled": bool(user.get("disabled")),
            }
            banned.append(item)
            if apply:
                registrations.set_status(row["id"], "rejected")
                rejected += 1

    sync_result = None
    if apply and rejected and sync:
        from backend import swiss_sync

        sync_result = swiss_sync.sync_allowlist()

    return {
        "tournament_id": tournament_id,
        "checked": len(rows),
        "apply": apply,
        "banned": banned,
        "rejected": rejected,
        "missing": missing,
        "errors": errors,
        "sync": sync_result,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Проверка участников на бан в Lichess")
    parser.add_argument("--apply", action="store_true", help="исключить забаненных")
    parser.add_argument("--no-sync", action="store_true", help="не обновлять allowList")
    parser.add_argument("--tournament-id", default=None, help="id турнира (по умолчанию активный)")
    parser.add_argument("--json", action="store_true", help="вывести отчёт в JSON")
    args = parser.parse_args()

    report = run_check(
        apply=args.apply,
        tournament_id=args.tournament_id,
        sync=not args.no_sync,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    print(f"Турнир: {report['tournament_id']}")
    print(f"Проверено одобренных заявок: {report['checked']}")
    if report["banned"]:
        print("Забаненные аккаунты:")
        for item in report["banned"]:
            flags = []
            if item["tosViolation"]:
                flags.append("tosViolation")
            if item["disabled"]:
                flags.append("disabled")
            print(
                f"  #{item['id']} {item['name']} (@{item['nick']}) — "
                f"{', '.join(flags)}"
            )
    else:
        print("Забаненных аккаунтов не найдено.")
    if report["missing"]:
        print("Не найдены на Lichess (404):")
        for item in report["missing"]:
            print(f"  #{item['id']} {item['name']} (@{item['nick']})")
    if report["errors"]:
        print("Ошибки проверки (не исключены, повторите позже):")
        for item in report["errors"]:
            print(f"  @{item['nick']}: {item['error']}")
    if args.apply:
        print(f"Исключено (rejected): {report['rejected']}")
        if report["sync"]:
            print(f"Синк allowList: {report['sync']}")
    else:
        print("Режим проверки без изменений. Для исключения добавьте --apply.")


if __name__ == "__main__":
    sys.exit(main())
