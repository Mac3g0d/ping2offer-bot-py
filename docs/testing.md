# Тесты

```bash
mise run test                            # всё, несколько секунд
uv run pytest -k blitz                   # по имени
uv run pytest tests/api/test_group.py    # один файл
uv run pytest --cov --cov-branch         # с покрытием
```

Docker, токен и сеть не нужны. Миграции создают базу один раз за прогон, каждый тест начинает со своей копии. Движок общий: он хранит скомпилированные запросы. Один тест идёт меньше 0,1 с.

| Каталог | Что проверяет |
|---|---|
| `tests/api` | Всё, где есть база или Telegram: сценарии, сервисы, рассылка, команды |
| `tests/unit` | Чистые функции, настройки, программа курса |
| `tests/migrations` | Миграции вверх и вниз, копия перед обновлением |
| `tests/fixtures`, `tests/factories`, `tests/consts.py` | Фикстуры, фабрики записей, константы |

## Главные фикстуры

| Фикстура | Что даёт |
|---|---|
| `bot_env` | Бот с преподавателем, группой и картой в поддельном Telegram из [aiogram.test](https://docs.aiogram.dev/en/latest/dispatcher/testing.html) |
| `teacher`, `student` | Преподаватель и Илья в `bot_env` |
| `click`, `press` | Нажать кнопку по тексту в последнем сообщении или по `callback_data`, как из давнего сообщения |
| `sent` | Тексты новых сообщений бота в чат, включая недоставленные |
| `unpaired` | Возвращает базу к состоянию сразу после установки |
| `sessions` | База этого бота. Проверяй результат новой транзакцией |
| `clock` | Время, которым управляет тест: `clock.time += DAY` |
| `ilya`, `timur`, `newcomer`, `alumnus` | Ученик на 1.1, на 3.3, заявка и выпускник |
| `quiz` | Ответы на вопросы без экранов |
| `delivery` | Рассылка без пауз |

## Пример

```python
@pytest.mark.usefixtures("newcomer")
async def test_application_can_be_withdrawn(bot_env: BotTestEnvironment, click: Click, sessions: Sessions) -> None:
    await bot_env.user(NEWCOMER).send("/start")

    await click(NEWCOMER, "Отозвать заявку")

    async with sessions.begin() as session:
        assert await PersonService(session=session).by_telegram_id(NEWCOMER) is None, "заявка осталась"
```

- `bot_env.user(ID).send(...)` пишет в личный чат, `bot_env.user(ID).in_(GROUP).send(...)` — в группу.
- Сообщения чата — `bot_env.chat(ID).messages`, запросы бота — `bot_env.calls`.
- Ошибку Telegram задаёт `bot_env.on(SendMessage).raises(TelegramNetworkError)`, через `with` она действует только внутри блока.
- Если бот должен промолчать или упасть, вызови `bot_env.assert_unhandled()`. Иначе необработанное обновление и ошибка обработчика роняют тест.

Длину текста, размер `callback_data` и пустые кнопки `aiogram.test` не проверяет, это делает `check_limits` в `tests/fixtures/telegram.py`.

## О чём помнить

- Не бери `async_session` вместе с `bot_env`: открытая сессия блокирует базу для бота.
- Отменил фоновую задачу — дождись её через `asyncio.gather(..., return_exceptions=True)`. Иначе база закроется раньше, и тесты могут зависнуть.
- Проверь новый тест возвратом дефекта: он должен упасть.
- `test_random_actions_never_break_the_bot` нажимает случайные и испорченные кнопки. Если он упал, в имени теста есть `seed`, с ним сбой повторится.
