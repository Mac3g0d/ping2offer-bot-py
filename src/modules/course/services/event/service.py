from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.models import Event

from .repo import EventRepository


class EventService(SQLAlchemyAsyncRepositoryService[Event, EventRepository]):
    repository_type = EventRepository
