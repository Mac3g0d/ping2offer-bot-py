from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Thanks


class ThanksRepository(SQLAlchemyAsyncRepository[Thanks]):
    model_type = Thanks
