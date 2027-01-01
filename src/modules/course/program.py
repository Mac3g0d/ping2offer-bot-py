from typing import Final

from core.settings import settings
from modules.course.schemas import Course


course: Final = Course.load(settings.storage.COURSE_FILE)
