from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Milestone


class MilestoneRepository(SQLAlchemyAsyncRepository[Milestone]):
    model_type = Milestone
