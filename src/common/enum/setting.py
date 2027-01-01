from enum import StrEnum


class SettingKey(StrEnum):
    OWNER = "owner"
    PAIR_CODE = "pair"
    PAIR_UNTIL = "until"
    BOT = "bot"
    USERNAME = "username"
    GROUP = "group"
    POST = "post"
    THREAD = "thread"
    DIRTY = "dirty"
    STAGE_CODES = "codes"
    QUIZ_STARTED = "quiz_started"
    AWARDS_FROM = "awards_from"
    AWARDS_CURSOR = "awards_cursor"
