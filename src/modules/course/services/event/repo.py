from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Event


class EventRepository(SQLAlchemyAsyncRepository[Event]):
    model_type = Event
