from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Preferences


class PreferencesRepository(SQLAlchemyAsyncRepository[Preferences]):
    model_type = Preferences
