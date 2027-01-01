from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Badge


class BadgeRepository(SQLAlchemyAsyncRepository[Badge]):
    model_type = Badge
