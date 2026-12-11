"""Access to the Alembic migration scripts from application code."""

from functools import lru_cache

from alembic.config import Config
from alembic.script import ScriptDirectory

from app.core.config import BACKEND_DIR

ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


@lru_cache
def head_revision() -> str | None:
    """The newest migration revision in the codebase (read once; scripts don't change at
    runtime)."""
    return ScriptDirectory.from_config(alembic_config()).get_current_head()
