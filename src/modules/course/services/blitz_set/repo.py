from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import BlitzSet


class BlitzSetRepository(SQLAlchemyAsyncRepository[BlitzSet]):
    model_type = BlitzSet
