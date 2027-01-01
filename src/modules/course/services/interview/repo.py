from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Interview


class InterviewRepository(SQLAlchemyAsyncRepository[Interview]):
    model_type = Interview
