from datetime import UTC, datetime
from typing import Final

from aiogram.enums import ChatType
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import SendMessage
from aiogram.types import Chat, ForumTopicCreated, WebhookInfo

from common.enum import NominationKind


def ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


TOKEN: Final = "123456:" + "A" * 35  # noqa: S105
BOT_ID: Final = 123456
BOT_USERNAME: Final = "CourseBot"

TEACHER: Final = 901
ILYA: Final = 1
TIMUR: Final = 2
NEWCOMER: Final = 3
STRANGER: Final = 202
GROUP: Final = -100
SUPERGROUP: Final = -1001
OTHER_GROUP: Final = -200
CHANNEL: Final = Chat(id=-1002, type=ChatType.CHANNEL, title="Канал")
BOARD_POST: Final = 18

MINUTE: Final = 60_000
HOUR: Final = 60 * MINUTE
DAY: Final = 24 * HOUR
WEEK: Final = 7 * DAY

MONDAY: Final = ms("2027-01-04T07:00:00Z")
JANUARY_FIRST: Final = "2027-01-01"
JANUARY_SECOND: Final = "2027-01-02"
JANUARY_FIRST_AFTERNOON: Final = datetime(2027, 1, 1, 13, tzinfo=UTC)
KAMCHATKA_BUTTON: Final = "city:11"
JANUARY: Final = "2027-01"
FEBRUARY: Final = "2027-02"
JANUARY_LAST_MOMENT: Final = ms("2027-01-31T21:59:59Z")
JANUARY_CLOSED: Final = ms("2027-01-31T22:00:00Z")

MESSAGE_LIMIT: Final = 4096
CALLBACK_LIMIT: Final = 64
STALE: Final = "устарело"
STUDENT_HOME: Final = "Текущий спринт"
TEACHER_HOME: Final = "⚙️ Преподаватель"
WAITING: Final = "ждёт подтверждения"
BROKEN_REPLIES: Final = {
    "disconnect": b"",
    "not json": b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\n???",
    "bad gateway": b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 3\r\n\r\n???",
    "garbage": b"not http\r\n\r\n",
}
THANKS: Final = f"/thanks@{BOT_USERNAME}"
NO_WEBHOOK: Final = WebhookInfo(url="", has_custom_certificate=False, pending_update_count=0)
RATE_LIMIT: Final = TelegramRetryAfter(method=SendMessage(chat_id=ILYA, text=""), message="Too Many Requests", retry_after=30)
MANUAL_MOVE: Final = f"move:{ILYA}:0:1"
DEFENSE_MOVE: Final = f"{MANUAL_MOVE}:pass"
TOPIC: Final = ForumTopicCreated(name="Вопросы", icon_color=0)
SLOW_REPLY_SECONDS: Final = 0.02
FAILURE: Final = "Не удалось завершить действие"

STUDENT_SCREENS: Final = {
    "map": "Путь сетевого инженера",
    "peers:0:0": "Ранг · Trainee",
    "peers:9:0": "Трудоустроен",
    "leaders": "январь 2027",
    "leaders:prev": "декабрь 2026",
    "leaders:all:0": "За всё время",
    "honors": "Предварительные результаты",
    "honors:prev": "Первый месяц в истории наград",
    "honors:rules": "Условия номинаций",
    "path": "▶ 1.1",
    "daily": "Вопрос дня",
    "blitz": "Блиц · 1/5",
    "stats": "Моя активность",
    "stats:xp": "Как получить XP?",
    "errors": "Ошибок пока нет",
    "awards": "Мои награды",
    "awards:list": "Мои номинации",
    "awards:help:0": "Вклад в сообщество",
    "zone": "Выбери часовой пояс",
    "offset": "Выбери часовой пояс",
    "utc:+05": "Екатеринбург",
    "shelf:1:0": "Мои медали",
}
TEACHER_SCREENS: Final = {
    "map": "Путь сетевого инженера",
    "leaders": "январь 2027",
    "honors:rules": "Условия номинаций",
    "settings": "Подключена группа",
    "detach": "Прекратить обновления?",
    "new": "три поля",
    "preview": "Банк вопросов",
    "preview:8:0": "common · 1/",
    "preview:0:999": TEACHER_HOME,
    "list:0": "Ученики · 2",
    "pending:0": "Заявки · 1",
    "person:3": "Сверь ID",
    "person:2": "Тимур · 3.3",
    "pick:1": "Выбери текущий этап",
    "delete:1": "Удалить запись",
    "shelf:0:0": "Каталог медалей",
    "shelf:2:0": "Медали · Тимур",
    "shelf:3:0": STALE,
    "person:999": STALE,
    "interviews:3": TEACHER_HOME,
    "job:1": TEACHER_HOME,
    "clearjob:1": STALE,
    "dropjob:1:x": STALE,
    "give:3:x": STALE,
}
RANDOM_STEPS: Final = 15
RANDOM_TEXTS: Final = ("/start", "/tz +5", "/tz", "привет", "DNS | Имя | Задача", "Network Engineer", "/unknown")
RANDOM_ARGUMENTS: Final = ("", "-1", "0", "99", "9" * 18, "x", "é", "pass")
RANDOM_ACTIONS: Final = {"say": 10, "thank": 5, "forge": 10, "tap": 65, "wait": 10}
PRIVATE_MODE: Final = 0o600
NOT_READY: Final = "Бот ещё не готов"
PAIR_COMMAND: Final = "/start "
ALREADY_PAIRED: Final = "уже подключён"
MALFORMED_BUTTONS: Final = ("", ":", "move", "set:1:0:99", "peers:x:y", "city:99", "answer:x:5", "item:1:abc", "ivok:1", "savejob:1")
TEACHER_ACTIONS: Final = ("move:1:0:5:pass", "grant:1:1", "remove:2:0:0", "unlink:-100:18", "person:2", "preview:0:0")
PENDING_ACTIONS: Final = ("map", "leaders", "daily", "peers:0:0", "shelf:3:0", "blitz")
SORTED_NAMES: Final = ["@fox", "7up", "Егор", "Ёжик", "Жанна", "яна", "anna", "Zed"]
SHUFFLED_NAMES: Final = ["Zed", "яна", "Ёжик", "Егор", "@fox", "Жанна", "7up", "anna"]
DEFENSE_EVENTS: Final = {"pass-0", "first"}
LEADER_KINDS: Final = {NominationKind.ACCURACY, NominationKind.STREAK, NominationKind.LEADER}
STREAK_KINDS: Final = {NominationKind.STREAK}
BAD_JOB_TITLES: Final = ("https://example.com", "Engineer @company", "Две\nстроки", "123", "x" * 65)
