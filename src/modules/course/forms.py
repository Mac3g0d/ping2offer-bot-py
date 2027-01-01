import secrets

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from modules.course.consts import FORM_TTL_SECONDS


class Forms(StatesGroup):
    identity = State()
    link = State()
    new_medal = State()
    interviews = State()
    interview_confirm = State()
    job = State()
    job_confirm = State()


@dataclass(frozen=True)
class Form:
    """Последняя показанная форма или подтверждение."""

    state: str
    data: dict[str, Any]

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def confirms(self, *, state: State, nonce: str, **expected: Any) -> bool:
        """Нажата кнопка именно этой формы, и с момента показа ничего не изменилось."""
        return (
            self.state == state.state
            and secrets.compare_digest(self["nonce"].encode(), nonce.encode())
            and all(self[name] == value for name, value in expected.items())
        )


async def open_form(*, context: FSMContext, state: State, now: int, ttl_seconds: int = FORM_TTL_SECONDS, **data: Any) -> str:
    nonce = str(uuid4())
    await context.set_state(state)
    await context.set_data({**data, "nonce": nonce, "expires": now + ttl_seconds * 1000})
    return nonce


async def read_form(*, context: FSMContext, now: int) -> Form | None:
    """None, если формы нет или её срок истёк."""
    state, data = await context.get_state(), await context.get_data()
    return Form(state=state, data=data) if state and data["expires"] > now else None
