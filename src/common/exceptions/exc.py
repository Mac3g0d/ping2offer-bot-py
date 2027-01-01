class AppError(Exception):
    pass


class ConfigError(AppError):
    """Ошибка настройки. Текст безопасно показывать в логах."""
