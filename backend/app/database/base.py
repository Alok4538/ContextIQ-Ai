"""Declarative base and column helpers shared by every ORM model.

Constraint and index names follow a fixed convention, so Alembic migrations are
deterministic and a constraint can be dropped by name in a later migration.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, MetaData, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    """UUID primary key, generated in Python so an object has its id before flush.

    The server default covers rows inserted outside the ORM (SQL scripts, migrations).
    """

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
        sort_order=-10,  # first column in CREATE TABLE, for readable `\d table` output
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), sort_order=10
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), sort_order=11
    )


def check_in(column: str, values: tuple[str, ...]) -> str:
    """SQL for a CHECK constraint restricting a text column to fixed values.

    A CHECK on a text column is used instead of a PostgreSQL ENUM type: adding a value
    is a one-line migration instead of ALTER TYPE, which can't run inside a transaction
    on older servers and can never remove a value.
    """
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"
