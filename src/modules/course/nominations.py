from typing import Final

from common.enum import NominationKind
from modules.course.schemas import Rule


NOMINATIONS: Final = {
    NominationKind.FIRST: Rule(title="🚀 Первая защита", xp=10, rule="Первая зачтённая защита за весь курс."),
    NominationKind.STREAK: Rule(title="🔥 Стабильность", xp=10, rule="В этом месяце серия достигла 28 дней или продолжалась дольше."),
    NominationKind.ACCURACY: Rule(
        title="🎯 Точность",
        xp=10,
        rule="От 90% верных ответов на вопросы дня при участии хотя бы 15 дней за месяц.",
    ),
    NominationKind.BLITZ: Rule(title="⚡ Эксперт блица", xp=10, rule="Завершить за месяц хотя бы 4 блица с результатом 5/5."),
    NominationKind.LEADER: Rule(title="🏆 Лидер месяца", xp=10, rule="Больше всего XP за вопросы дня и блицы."),
    NominationKind.PROGRESS: Rule(title="📈 Прогресс месяца", xp=10, rule="Больше всего зачтённых защит за месяц."),
    NominationKind.HELP: Rule(
        title="🤝 Вклад в сообщество",
        xp=50,
        rule="Больше всего благодарностей от разных учеников за месяц.",
    ),
    NominationKind.INTERVIEWS: Rule(
        title="💼 Собеседования",
        xp=100,
        rule="Больше всего подтверждённых собеседований за месяц. "
        "Каждый участник также получает 20 XP за каждое подтверждённое собеседование.",
    ),
}
