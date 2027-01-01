from typing import Final


PENDING: Final = -1

RANKS: Final = {
    "1.1": "Trainee",
    "1.2": "IT Support Intern",
    "2.1": "IT Support Engineer",
    "2.2": "Network Support Engineer",
    "3.1": "Junior Network Engineer",
    "3.2": "Routing Specialist",
    "3.3": "Core Network Engineer",
    "4": "Network Engineer",
}
FINAL_RANK: Final = RANKS["4"]
GRADUATE_RANK: Final = "🎓 Alumni"

COLLECTION_BADGES: Final = ((3, "🥉 Коллекционер"), (5, "🥈 Энтузиаст"), (10, "🥇 Эксперт"))
FULL_COLLECTION_BADGE: Final = "💎 Полная коллекция"
MEDAL_LIMITS: Final = (26, 35, 360)
JOB_LIMIT: Final = 64

BOARD_LIMIT: Final = 4000
BOARD_TITLE: Final = "🌐 Путь сетевого инженера"
SPRINT_MARKS: Final = "🟢🔵🟣🟠"

SECTIONS: Final = ("1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "3.3", "4", "common")
COMMON_SECTION: Final = "common"
ROTATION: Final = ("1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "3.3")
CHOICES: Final = 3
BLITZ_SIZE: Final = 5
BLITZ_MEMORY_WEEKS: Final = 5
BLITZ_XP: Final = 5
DAILY_XP: Final = 10
STREAK_CYCLE_DAYS: Final = 30
STREAK_BONUSES: Final = ((20, 15), (10, 10), (2, 5))
INTERVIEW_XP: Final = 20

STREAK_GOAL_DAYS: Final = 28
ACCURACY_MIN_ANSWERS: Final = 15
ACCURACY_PERCENT: Final = 90
PERFECT_BLITZES: Final = 4

FORM_TTL_SECONDS: Final = 600
LINK_TTL_SECONDS: Final = 300

SEND_FROM: Final = "10:00"
SEND_UNTIL: Final = "21:00"
SEND_PAUSE_SECONDS: Final = 0.11
RETRY_BASE_SECONDS: Final = 60
RETRY_MAX_SECONDS: Final = 3600
RETRY_MAX_POWER: Final = 6
