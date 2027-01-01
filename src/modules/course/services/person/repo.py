from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Person


class PersonRepository(SQLAlchemyAsyncRepository[Person]):
    model_type = Person
