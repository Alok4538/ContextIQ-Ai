"""Links from an assistant message to the chunks it cited.

A citation keeps a snapshot of what was cited (file name, page, quoted text), so
chat history stays readable after the source document is deleted: the foreign keys
are then set to NULL and the snapshot remains.
"""

import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class Citation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "citations"
    __table_args__ = (
        # One row per [n] marker in the answer.
        UniqueConstraint("message_id", "citation_number"),
        CheckConstraint("citation_number > 0", name="citation_number_positive"),
        CheckConstraint("page_number IS NULL OR page_number > 0", name="page_number_positive"),
    )

    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    citation_number: Mapped[int] = mapped_column(Integer)  # the n in "[n]"
    # Snapshot at answer time.
    document_filename: Mapped[str] = mapped_column(String(255))
    page_number: Mapped[int | None] = mapped_column(Integer)
    quote: Mapped[str] = mapped_column(Text)
    relevance_score: Mapped[float | None] = mapped_column(Float)
