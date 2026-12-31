"""Только подключение фикстур. Сами фикстуры — в tests/fixtures, фабрики — в tests/factories."""

pytest_plugins = [
    "tests.fixtures.database",
    "tests.fixtures.people",
    "tests.fixtures.quiz",
    "tests.fixtures.telegram",
    "tests.fixtures.server",
    "tests.fixtures.environment",
    "tests.fixtures.migrations",
]
