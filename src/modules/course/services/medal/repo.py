from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Medal


class MedalRepository(SQLAlchemyAsyncRepository[Medal]):
    model_type = Medal
