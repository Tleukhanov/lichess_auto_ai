# lichess_auto_ai — автоматизация шахматной федерации

Сайт и инструменты федерации: турниры Lichess, регистрация участников,
стартовый список, модерация заявок в Telegram и проверка блиц-партий.

## Что работает

- **Сайт** (FastAPI + ванильный JS, Heroku): вкладки «Турнир», «Итоги», «Архив», «Активность».
- **Турнир:** «Открытый турнир», 6 декабря, 19:30, контроль 5+0, 11 туров. Параметры — в `backend/tournament_config.py`.
- **Регистрация:** ФИО, телефон, год рождения, пол, регион (ВКО/Абай), разряд (обязательный список до КМС), Lichess-ник. FIDE ID хранится только в БД. Блиц-рейтинг и число блиц-партий подтягиваются с Lichess.
- **Модерация в Telegram:** заявка приходит с кнопками «Одобрить/Отклонить»; при отказе — отдельный выбор «Отправить сообщение / Без сообщения» с текстом причины.
- **Валидатор 100 блиц-партий:** если у участника меньше 100 блиц-партий, админу приходит запрос на отправку предупреждения (ссылка на п. 10.2 положения). У Lichess лимит ~20 новых личных сообщений в сутки, поэтому рассылка не массовая.
- **Стартовый список:** только одобренные, сортировка по блиц-рейтингу → разряду → имени. Телефон и FIDE ID наружу не отдаются.
- **Итоги/архив:** Results по месяцам (навигация ◀ ▶), прошедшие турниры, активность клуба.
- **Данные:** `backend/db/federation.db` — снапшот турниров/результатов Lichess; регистрации — в Postgres (`DATABASE_URL`).
- **Авто-деплой:** GitHub Actions (`main`) → Heroku `chess-abay-online`.

## Структура

```
backend/
  webapi.py              FastAPI: API + раздача фронта
  telegram.py            бот аппрува, webhook, уведомления
  blitz_check.py         проверка 100 блиц-партий, сообщения в Lichess
  tournament_config.py   название/дата/контроль турнира
  lichess_auto/          клиент Lichess, создание турниров, расписание
  db/
    analytics.py         итоги месяца, тиры активности
    members.py           синк состава клуба
    results.py           синк турниров и результатов (несколько аккаунтов)
    registrations.py     заявки в Postgres (SQLite-фолбэк для разработки)
    weekly.py            недельный отчёт
frontend/
  index.html, app.js, style.css
  instruction-ru.pdf, instruction-kk.pdf   инструкции по регистрации
whatsapp_auto/           WhatsApp-бот (Green API)
.github/workflows/deploy.yml   деплой на Heroku
```

## Локальный запуск

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # заполнить переменные
uvicorn backend.webapi:app --host 127.0.0.1 --port 8000
```

## Переменные окружения

- `LICHESS_TOKEN`, `LICHESS_USERNAME` — токен и ник бота Lichess.
- `LICHESS_CREATORS` — аккаунты, создающие турниры (через запятую).
- `DATABASE_URL` — Postgres для регистраций; пусто → локальный SQLite `registrations.db`.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ADMIN_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET` — Telegram-аппрув.
- `WAHA_*`, `LLM_*` — WhatsApp-бот (если используется).

## Деплой

Push в `main` запускает GitHub Actions → Heroku. Heroku config vars задаются отдельно
(`DATABASE_URL`, `LICHESS_TOKEN`, `TELEGRAM_*`). Сайт: `https://chess-abay-online-384c3a381705.herokuapp.com/`.

## Заметки

- Репозиторий публичный; в нём только `federation.db` с открытыми данными Lichess. Личные данные заявок — в Postgres.
- Пингер для Heroku не нужен: dyno Basic не засыпает.

---

**Build. Learn. Understand.**
© Ералы Тлеуханов · [tleukhanov.me](https://tleukhanov.me)
