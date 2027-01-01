from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import EarnedMedal


class EarnedMedalRepository(SQLAlchemyAsyncRepository[EarnedMedal]):
    model_type = EarnedMedal
