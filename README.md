# Ping2Offer — бот «Путь сетевого инженера»

Telegram-бот одной учебной группы с одним преподавателем. Показывает общую карту прогресса и обновляет её после каждой защиты. В личке ученик получает вопрос дня, проходит недельный блиц, копит XP, медали и номинации. Материалы и задания остаются в Notion, обмена с ним нет.

| | |
|---|---|
| Роль | Telegram-бот, long polling, входящих портов нет |
| Стек | Python 3.14, aiogram 3, SQLAlchemy 2, Advanced Alchemy, Alembic, SQLite (aiosqlite), structlog |
| Доступ | Личный чат с ботом и одна группа |

## Требования

- Запуск: Docker с Compose v2, доступ к Docker Hub и api.telegram.org
- Разработка: [mise](https://mise.jdx.dev), он поставит Python 3.14 и uv
- Отдельный бот из [@BotFather](https://t.me/BotFather) с разрешением на добавление в группы

## Запуск

```bash
git clone https://github.com/Mac3g0d/ping2offer-bot-py.git ping2offer
cd ping2offer
(umask 077; cp .env.example .env)   # впиши токен в TOKEN
docker compose up -d --build
docker compose exec bot .venv/bin/python src/cli.py pair
```

Последняя команда покажет код привязки преподавателя. Дальше — [руководство](docs/guide.md).

## Конфигурация

Переменные описаны в [`.env.example`](.env.example). Для запуска нужна одна:

| Переменная | Назначение | Обязательна | Где взять |
|---|---|:-:|---|
| `TOKEN` | Токен бота | да | BotFather |

Программа курса — в `src/core/course.json`, вопросы — в `src/modules/course/questions.json`.

## Команды

Для разработки, на сервере mise не нужен:

| Команда | Что делает |
|---|---|
| `mise install`, `mise run install` | Python, uv и зависимости |
| `mise run start`, `mise run pair` | Локальный бот с отдельным тестовым токеном и код привязки |
| `mise run ci` | Линтер, типы и тесты, как в CI |
| `mise run format` | Исправить форматирование |
| `mise run migration "что меняется"` | Новая миграция по изменениям моделей |

## Документация

- [Установка и ведение группы](docs/guide.md)
- [Правила: этапы, XP, номинации](docs/rules.md)
- [Эксплуатация и частые проблемы](docs/operations.md)
- [Устройство бота](docs/architecture.md), [база](docs/database.md), [тесты](docs/testing.md)
- [Инструкции для агентов](AGENTS.md)
