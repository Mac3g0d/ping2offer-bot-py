from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from modules.course.models import Setting


class SettingRepository(SQLAlchemyAsyncRepository[Setting]):
    model_type = Setting
