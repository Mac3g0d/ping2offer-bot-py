from aiogram import F, Router
from aiogram.enums import ChatType

from modules.course.filters import is_student, is_teacher

from . import activity, errors, fallback, group, identity, interview, job, pairing, roster, shared, student, teacher


teacher_router = Router(name="teacher")
teacher_router.message.filter(is_teacher)
teacher_router.callback_query.filter(is_teacher)
teacher_router.include_routers(teacher.router, roster.router, roster.card_router, interview.router, job.router)

student_router = Router(name="student")
student_router.message.filter(is_student)
student_router.callback_query.filter(is_student)
student_router.include_routers(student.router, activity.router)

private_router = Router(name="private")
private_router.message.filter(F.chat.type == ChatType.PRIVATE)
private_router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
private_router.include_routers(
    pairing.router,
    shared.router,
    teacher_router,
    identity.router,
    student_router,
    fallback.router,
)

course_router = Router(name="course")
course_router.include_routers(errors.router, group.router, private_router)


__all__ = ["course_router"]
