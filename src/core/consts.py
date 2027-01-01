from pathlib import Path
from typing import Final


PROJECT_ROOT: Final = Path(__file__).parents[2]

SQLITE_BUSY_TIMEOUT_SECONDS: Final = 5
REQUEST_TIMEOUT_SECONDS: Final = 15
POLLING_TIMEOUT_SECONDS: Final = 25
SHUTDOWN_TIMEOUT_SECONDS: Final = 30
TICK_SECONDS: Final = 20
BOARD_RETRY_SECONDS: Final = 120
PAIR_CODE_TTL_MS: Final = 600_000
