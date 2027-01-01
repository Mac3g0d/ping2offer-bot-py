from polyfactory.pytest_plugin import register_fixture

from modules.course.models import Job
from tests.factories.base import BaseFactory


@register_fixture
class JobFactory(BaseFactory[Job]):
    title = "Network Engineer"
    visible = False
