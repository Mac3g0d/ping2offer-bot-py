from enum import StrEnum


class NominationKind(StrEnum):
    FIRST = "first"
    STREAK = "streak"
    ACCURACY = "accuracy"
    BLITZ = "blitz"
    LEADER = "leader"
    PROGRESS = "progress"
    HELP = "help"
    INTERVIEWS = "interviews"
