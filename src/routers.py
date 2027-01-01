from aiogram import Router

from modules.course.routers import course_router


router = Router(name="root")
router.include_router(course_router)
