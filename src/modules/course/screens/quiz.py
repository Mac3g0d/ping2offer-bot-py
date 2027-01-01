from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from common.clock import Calendar, shift, zone_name
from common.enum import QuestionKind
from common.keyboard import HOME, Keyboard, arrows, btn
from modules.course.bank import BANK
from modules.course.consts import BLITZ_SIZE, COMMON_SECTION, DAILY_XP, SECTIONS
from modules.course.models import Question
from modules.course.schemas import Answer, Blitz, Screen, Streak
from modules.course.services import NominationService, PreferencesService, QuestionService


LETTERS: Final = "АБВ"
ZONE_ROW: Final = [btn(text="🕙 Часовой пояс", data="zone")]

XP_HELP: Final = """💡 Как получить XP?

📅 Вопрос дня
У тебя одна попытка до полуночи по местному времени. Если рассылка включена и ты ещё не ответил, вопрос придёт в 10:00.

🔥 XP за верный ответ с учётом серии
Дни 1–2 · 10 XP
Дни 3–10 · 15 XP
Дни 11–20 · 20 XP
Дни 21–30 · 25 XP

Ошибка даёт 0 XP, но сохраняет серию. Если пропустить день, серия прервётся. На 31-й день серия продолжается, а за верный ответ снова дают 10 XP.

⚡ Блиц недели
С понедельника по воскресенье у всех 5 общих вопросов. Можно проходить по частям. За каждый верный ответ +5 XP, максимум 25 XP. Блиц не влияет на серию.

🏅 Номинации и собеседования
За каждое подтверждённое собеседование сразу +20 XP. В конце месяца лидерам по собеседованиям ещё +100 XP, за вклад в сообщество +50 XP, за остальные номинации по +10 XP.

🏆 Рейтинги
В месячном рейтинге учитываются только вопросы дня и блицы. Каждый месяц все начинают с нуля. В общий рейтинг также идут XP за собеседования и номинации. Ранг зависит от этапа курса."""  # noqa: E501


def blitz_summary(blitz: Blitz) -> str:
    if not blitz.n:
        return "⚡ Блиц недели · ещё не начат"
    if not blitz.done:
        return f"⚡ Блиц · пройдено {blitz.n}/{BLITZ_SIZE} · верно {blitz.correct} · {blitz.xp} XP"
    return f"⚡ Блиц завершён · {blitz.correct}/{BLITZ_SIZE} верно · {blitz.xp} XP"


def result_links() -> Keyboard:
    return [
        [btn(text="📊 Моя активность", data="stats"), btn(text="🏆 Рейтинги", data="leaders")],
        [btn(text="Разобрать ошибки", data="errors")],
        HOME,
    ]


async def question_screen(*, session: AsyncSession, person_id: UUID, kind: QuestionKind, now: int, auto: bool = False) -> Screen | None:
    """None бывает только у рассылки (auto): отправлять нечего."""
    service = QuestionService(session=session)
    questions = await service.issue(person_id=person_id, kind=kind, now=now)
    today = await service.today(person_id=person_id, now=now)
    blitz = await service.repository.blitz(person_id=person_id, week=today.week)
    question = next((q for q in questions if q.answered is None), None)
    if question:
        configured = await PreferencesService(session=session).saved(person_id)
        return _open_question(question=question, today=today, blitz=blitz, offer_zone=auto or not configured)
    if auto:
        return None
    if not questions:
        return Screen("После смены пояса дождись начала следующего периода.", [ZONE_ROW, HOME])
    if kind == QuestionKind.DAY:
        return answer_screen(answer=Answer(question=questions[0], repeated=True), blitz=blitz)
    return Screen(f"{blitz_summary(blitz)}\nСледующий блиц откроется {shift(day=today.week, days=7)}.", result_links())


def _open_question(*, question: Question, today: Calendar, blitz: Blitz, offer_zone: bool) -> Screen:
    daily = question.kind == QuestionKind.DAY
    if daily:
        title = f"Вопрос дня · {question.section} · {today.day}"
        footer = "Одна попытка до полуночи · " + zone_name(today.zone)
    else:
        title = f"⚡ Блиц · {question.slot + 1}/{BLITZ_SIZE} · до конца {shift(day=today.week, days=6)}"
        footer = "Одна попытка · 5 XP за верный ответ"
    options = [f"{letter}. {text}" for letter, text in zip(LETTERS, question.body["options"], strict=True)]
    keyboard = [[btn(text=letter, data=f"answer:{question.token}:{i}") for i, letter in enumerate(LETTERS)]]
    if daily and not blitz.done:
        keyboard.append([btn(text=f"⚡ Блиц недели · {blitz.n}/{BLITZ_SIZE}", data="blitz")])
    if daily and offer_zone:
        keyboard.append(ZONE_ROW)
    return Screen("\n".join([title, "", question.body["prompt"], "", *options, "", footer]), [*keyboard, HOME])


def answer_screen(*, answer: Answer, blitz: Blitz) -> Screen:
    question, body = answer.question, answer.question.body
    daily = question.kind == QuestionKind.DAY
    streak = Streak(question.streak or 0)
    text: list[str] = []
    keyboard: Keyboard = []
    if answer.repeated and daily:
        text += ["✅ Ответ за сегодня уже учтён.", ""]
    else:
        head = "Ответ уже учтён." if answer.repeated else "✅ Верно!" if question.correct else "Ответ неверный."
        text += [head, body["prompt"], "Твой ответ — " + body["options"][question.choice]]
        if not question.correct:
            text.append("Верный ответ — " + body["options"][body["key"]])
        text += [body["note"], ""]
    if daily:
        extra = streak.bonus
        if question.correct:
            text.append(f"+{question.xp} XP" + (f" ({DAILY_XP} + {extra} за серию)" if extra else ""))
        else:
            text.append("0 XP · Ответ засчитан в серию.")
        text.append(f"🔥 Серия · {streak.days} дн.   |   Цикл · {streak.cycle_day}/30")
        if not blitz.done:
            keyboard.append([btn(text=f"⚡ Блиц недели · {blitz.n}/{BLITZ_SIZE}", data="blitz")])
    else:
        text += [f"За ответ · {question.xp} XP", blitz_summary(blitz)]
        if not blitz.done:
            keyboard.append([btn(text=f"Дальше · {blitz.n + 1}/{BLITZ_SIZE}", data="blitz")])
    return Screen("\n".join(text), [*keyboard, *result_links()])


async def mistakes_screen(*, session: AsyncSession, person_id: UUID, page: int | None) -> Screen:
    n = max(0, page or 0)
    mistakes = await QuestionService(session=session).mistakes(person_id=person_id, n=n)
    question = mistakes.question
    if not question:
        return Screen("Ошибок пока нет. Здесь появятся вопросы с разбором.")
    body = question.body
    text = [
        f"Разбор · {n + 1}/{mistakes.count} · {question.answered}",
        body["prompt"],
        "Твой ответ — " + body["options"][question.choice],
        "Верный ответ — " + body["options"][body["key"]],
        body["note"],
    ]
    nav = arrows(page=n, pages=mistakes.count, prefix="errors:")
    return Screen("\n\n".join(text), [*nav, [btn(text="Моя активность", data="stats")], HOME])


async def stats_screen(*, session: AsyncSession, person_id: UUID, now: int) -> Screen:
    service = QuestionService(session=session)
    today = await service.today(person_id=person_id, now=now)
    streak = await service.streak(person_id=person_id, today=today)
    following = Streak(streak + 1)
    points = await NominationService(session=session).points(person_id=person_id, month=today.month, now=now)
    last = await service.repository.last_daily(person_id)
    totals = await service.repository.daily_totals(person_id)
    blitz = await service.repository.blitz(person_id=person_id, week=today.week)
    text = [
        "📊 Моя активность · " + zone_name(today.zone),
        "Сегодня · " + ("ответ принят" if last and last.period == today.day else "вопрос открыт"),
        f"Вопросы дня · {totals.correct} верных из {totals.answered}",
        f"🔥 Серия · {streak} дн.   |   Рекорд · {totals.best_streak}",
        f"Следующий верный ответ · {DAILY_XP + following.bonus} XP (день цикла {following.cycle_day})",
        blitz_summary(blitz),
        "",
        f"За месяц · {points.monthly} XP",
        f"За всё время · {points.total} XP",
    ]
    return Screen(
        "\n".join(text),
        [
            [btn(text="Вопрос дня", data="daily"), btn(text="⚡ Блиц", data="blitz")],
            [btn(text="Мои ошибки", data="errors"), btn(text="🏆 Рейтинги", data="leaders")],
            [btn(text="Как получить XP?", data="stats:xp"), *ZONE_ROW],
            HOME,
        ],
    )


def xp_screen() -> Screen:
    return Screen(
        XP_HELP,
        [
            [btn(text="Условия номинаций", data="honors:rules")],
            [btn(text="🕙 Сменить часовой пояс", data="zone")],
            [btn(text="📊 Моя активность", data="stats")],
            HOME,
        ],
    )


def bank_screen() -> Screen:
    rows = [
        [btn(text=f"{'Общий блиц' if section == COMMON_SECTION else section} · {len(BANK[section])}", data=f"preview:{i}:0")]
        for i, section in enumerate(SECTIONS)
    ]
    return Screen("Банк вопросов · выбери раздел. Знакомство с вопросами не даёт XP.", [*rows, HOME])


def bank_question_screen(*, section: int, index: int) -> Screen | None:
    """None, если вопроса с таким номером нет."""
    code = SECTIONS[section]
    rows = BANK[code]
    if not 0 <= index < len(rows):
        return None
    prompt, correct, *wrong, note = rows[index]
    text = [f"{code} · {index + 1}/{len(rows)}", prompt, "✓ " + correct, *(f"• {option}" for option in wrong), note]
    nav = arrows(page=index, pages=len(rows), prefix=f"preview:{section}:", back="Предыдущий", more="Следующий")
    return Screen("\n".join(text), [*nav, [btn(text="Все разделы", data="preview")], HOME])
