from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Job


class JobRepository(SQLAlchemyAsyncRepository[Job]):
    model_type = Job
