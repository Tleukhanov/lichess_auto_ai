"""Активный турнир, на который идёт регистрация.

Пока турнир не создан на Lichess — lichess_id пустой, на сайте показываем
карточку «предстоящий». Когда создашь арену/швейцарку — впиши её id.
"""

ACTIVE_TOURNAMENT = {
    "id": "charity-2026-12-06",
    "name": "Открытый турнир",
    "date": "2026-12-06",
    "time": "19:30",
    "time_control": "5+0",
    "rounds": 11,
    "federations": ["ВКО", "Абай"],
    "lichess_id": "EqcQcYYz",
    "lichess_url": "https://lichess.org/swiss/EqcQcYYz",
    "registration_open": False,
    "finished": True,
    "note": "Турнир завершён. Итоги предварительные — будет античитерская проверка. Призы выдаются только после неё.",
}
