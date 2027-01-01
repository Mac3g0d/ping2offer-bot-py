# Ping2Offer — бот «Путь сетевого инженера»

Telegram-бот одной учебной группы с одним преподавателем. Показывает общую карту прогресса и обновляет её после каждой защиты. В личке ученик получает вопрос дня, проходит недельный блиц, копит XP, медали и номинации. Материалы и задания остаются в Notion, обмена с ним нет.

| | |
|---|---|
| Роль | Telegram-бот, long polling, входящих портов нет |
| Стек | Python 3.14, aiogram 3, SQLAlchemy 2, Advanced Alchemy, Alembic, SQLite (aiosqlite), structlog |
| Доступ | Личный чат с ботом и одна группа |

## Требования

- [mise](https://mise.jdx.dev/getting-started.html): через него идут все команды проекта, он же ставит Python 3.14 и uv
- Docker с Compose v2, доступ к Docker Hub и api.telegram.org
- Отдельный бот из [@BotFather](https://t.me/BotFather) с разрешением на добавление в группы

## Запуск

Сначала установи [mise](https://mise.jdx.dev/getting-started.html), без него команды ниже не сработают.

```bash
git clone https://github.com/Mac3g0d/ping2offer-bot-py.git ping2offer
cd ping2offer
mise trust && mise install          # разрешить mise.toml, поставить Python и uv
(umask 077; cp .env.example .env)   # впиши токен в TOKEN
mise run docker:up
mise run docker:pair
```

Последняя команда покажет код привязки преподавателя. Дальше — [руководство](docs/guide.md).

## Конфигурация

Переменные описаны в [`.env.example`](.env.example). Для запуска нужна одна:

| Переменная | Назначение | Обязательна | Где взять |
|---|---|:-:|---|
| `TOKEN` | Токен бота | да | BotFather |

Программа курса — в `src/core/course.json`, вопросы — в `src/modules/course/questions.json`.

## Команды

Полный список покажет `mise tasks`.

| Команда | Что делает |
|---|---|
| `mise run docker:up`, `mise run docker:pair` | Собрать и запустить бота в Docker, код привязки |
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
