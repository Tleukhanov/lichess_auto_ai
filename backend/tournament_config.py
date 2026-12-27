"""Активный турнир, на который идёт регистрация.

Пока турнир не создан на Lichess — lichess_id пустой, на сайте показываем
карточку «предстоящий». Когда создашь арену/швейцарку — впиши её id.
"""

ACTIVE_TOURNAMENT = {
    "id": "charity-2026-12-30",
    "name": "Новогодний турнир",
    "date": "2026-12-30",
    "time": "19:30",
    "time_control": "5+0",
    "rounds": 11,
    "federations": ["ВКО", "Абай"],
    "lichess_id": "FLZXb2Ds",
    "lichess_url": "https://lichess.org/swiss/FLZXb2Ds",
    "registration_open": True,
    "finished": False,
}
