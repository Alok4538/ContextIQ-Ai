"""Integration tests for the database schema (Phase 2).

These check guarantees the database itself enforces, so later phases can rely on them:
constraints, cascades, the workspace-consistency foreign key, generated full-text vectors
and vector search. They run against a real PostgreSQL + pgvector (see conftest.py).
"""

import hashlib
import itertools
import uuid

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.migrations import head_revision
from app.database.models import (
    Base,
    Citation,
    Conversation,
    Document,
    DocumentChunk,
    Message,
    User,
    Workspace,
    WorkspaceMember,
)
from app.health.service import HealthCheckError, check_database

DIMENSIONS = get_settings().embedding_dimensions
_counter = itertools.count()


# --- Factories ----------------------------------------------------------------------------


def make_user(db: Session, email: str | None = None) -> User:
    user = User(email=email or f"user{next(_counter)}@example.com", password_hash="x")
    db.add(user)
    db.flush()
    return user


def make_workspace(db: Session, owner: User | None = None) -> Workspace:
    workspace = Workspace(name=f"Workspace {next(_counter)}")
    db.add(workspace)
    db.flush()
    if owner is not None:
        db.add(WorkspaceMember(workspace_id=workspace.id, user_id=owner.id, role="owner"))
        db.flush()
    return workspace


def make_document(db: Session, workspace: Workspace, content: bytes | None = None) -> Document:
    content = content if content is not None else f"file {next(_counter)}".encode()
    document = Document(
        workspace_id=workspace.id,
        filename="report.pdf",
        content_type="application/pdf",
        size_bytes=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
        storage_path=f"{workspace.id}/{uuid.uuid4()}.pdf",
    )
    db.add(document)
    db.flush()
    return document


def unit_vector(axis: int) -> list[float]:
    """A unit vector along one axis: cosine distance between different axes is 1."""
    vector = [0.0] * DIMENSIONS
    vector[axis] = 1.0
    return vector


def make_chunk(
    db: Session,
    document: Document,
    *,
    index: int = 0,
    content: str = "Quarterly revenue grew by twelve percent.",
    embedding: list[float] | None = None,
    workspace_id: uuid.UUID | None = None,
) -> DocumentChunk:
    chunk = DocumentChunk(
        document_id=document.id,
        workspace_id=workspace_id or document.workspace_id,
        chunk_index=index,
        content=content,
        token_count=len(content.split()),
        page_number=1,
        embedding=embedding or unit_vector(0),
    )
    db.add(chunk)
    db.flush()
    return chunk


def assert_violates(db: Session, constraint: str) -> None:
    """Flush pending changes and assert they fail on the named constraint."""
    with pytest.raises(IntegrityError) as excinfo:
        db.flush()
    assert excinfo.value.orig is not None
    assert excinfo.value.orig.diag.constraint_name == constraint  # type: ignore[attr-defined]
    db.rollback()


# --- Migrations -----------------------------------------------------------------------------


def test_migrations_match_models(db_engine: Engine) -> None:
    """Every model change must come with a migration (the same check as `alembic check`)."""
    with db_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_database_is_at_head_revision(db: Session) -> None:
    assert db.scalar(text("SELECT version_num FROM alembic_version")) == head_revision()


# --- Users and workspaces -------------------------------------------------------------------


def test_user_email_is_unique(db: Session) -> None:
    make_user(db, "ada@example.com")
    db.add(User(email="ada@example.com", password_hash="x"))
    assert_violates(db, "uq_users_email")


def test_user_email_must_be_stored_lowercase(db: Session) -> None:
    db.add(User(email="Ada@Example.com", password_hash="x"))
    assert_violates(db, "ck_users_email_lowercase")


def test_user_defaults(db: Session) -> None:
    user = make_user(db)
    db.refresh(user)
    assert user.is_active is True
    assert user.created_at is not None
    assert "password" not in repr(user)


def test_workspace_has_at_most_one_owner(db: Session) -> None:
    owner, other = make_user(db), make_user(db)
    workspace = make_workspace(db, owner)
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=other.id, role="owner"))
    assert_violates(db, "uq_workspace_members_one_owner")


def test_workspace_allows_many_members(db: Session) -> None:
    workspace = make_workspace(db, make_user(db))
    for _ in range(2):
        db.add(WorkspaceMember(workspace_id=workspace.id, user_id=make_user(db).id, role="member"))
    db.flush()
    count = db.scalar(select(func.count()).where(WorkspaceMember.workspace_id == workspace.id))
    assert count == 3


def test_member_role_is_validated(db: Session) -> None:
    workspace = make_workspace(db)
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=make_user(db).id, role="admin"))
    assert_violates(db, "ck_workspace_members_role_valid")


def test_workspace_name_cannot_be_blank(db: Session) -> None:
    db.add(Workspace(name="   "))
    assert_violates(db, "ck_workspaces_name_not_blank")


# --- Documents --------------------------------------------------------------------------------


def test_document_defaults_to_uploaded(db: Session) -> None:
    document = make_document(db, make_workspace(db))
    db.refresh(document)
    assert document.status == "uploaded"
    assert document.chunk_count == 0


def test_duplicate_upload_rejected_within_workspace_only(db: Session) -> None:
    first, second = make_workspace(db), make_workspace(db)
    make_document(db, first, b"same bytes")
    make_document(db, second, b"same bytes")  # another workspace: allowed

    db.add(
        Document(
            workspace_id=first.id,
            filename="copy.pdf",
            content_type="application/pdf",
            size_bytes=10,
            content_hash=hashlib.sha256(b"same bytes").hexdigest(),
            storage_path="elsewhere.pdf",
        )
    )
    assert_violates(db, "uq_documents_workspace_id_content_hash")


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"status": "done"}, "ck_documents_status_valid"),
        ({"status": "failed"}, "ck_documents_error_iff_failed"),  # failed without a message
        ({"error_message": "boom"}, "ck_documents_error_iff_failed"),  # message, not failed
        ({"content_hash": "ABC"}, "ck_documents_content_hash_sha256"),
        ({"size_bytes": 0}, "ck_documents_size_positive"),
    ],
)
def test_document_constraints(db: Session, changes: dict[str, object], constraint: str) -> None:
    document = make_document(db, make_workspace(db))
    with pytest.raises(IntegrityError) as excinfo:
        db.execute(update(Document).where(Document.id == document.id).values(**changes))
    assert excinfo.value.orig.diag.constraint_name == constraint  # type: ignore[union-attr]


def test_failed_document_with_message_is_valid(db: Session) -> None:
    document = make_document(db, make_workspace(db))
    document.status = "failed"
    document.error_message = "Could not extract text"
    db.flush()


# --- Chunks -----------------------------------------------------------------------------------


def test_chunk_workspace_must_match_its_document(db: Session) -> None:
    """The security guarantee behind workspace-filtered retrieval: a chunk can't be filed
    under a workspace other than its document's."""
    document = make_document(db, make_workspace(db))
    other_workspace = make_workspace(db)
    db.add(
        DocumentChunk(
            document_id=document.id,
            workspace_id=other_workspace.id,
            chunk_index=0,
            content="leaked",
            token_count=1,
            embedding=unit_vector(0),
        )
    )
    assert_violates(db, "fk_document_chunks_document_id_workspace_id_documents")


def test_chunk_index_is_unique_per_document(db: Session) -> None:
    document = make_document(db, make_workspace(db))
    make_chunk(db, document, index=0)
    db.add(
        DocumentChunk(
            document_id=document.id,
            workspace_id=document.workspace_id,
            chunk_index=0,
            content="again",
            token_count=1,
            embedding=unit_vector(0),
        )
    )
    assert_violates(db, "uq_document_chunks_document_id_chunk_index")


def test_embedding_dimension_is_enforced(db: Session) -> None:
    document = make_document(db, make_workspace(db))
    db.add(
        DocumentChunk(
            document_id=document.id,
            workspace_id=document.workspace_id,
            chunk_index=0,
            content="short vector",
            token_count=2,
            embedding=[1.0, 0.0, 0.0],
        )
    )
    with pytest.raises(Exception, match=f"expected {DIMENSIONS} dimensions, not 3"):
        db.flush()
    db.rollback()


def test_search_vector_is_generated_from_content(db: Session) -> None:
    document = make_document(db, make_workspace(db))
    chunk = make_chunk(db, document, content="The companies were growing rapidly.")

    matches = db.scalars(
        select(DocumentChunk.id).where(
            DocumentChunk.search_vector.op("@@")(func.websearch_to_tsquery("english", "company"))
        )
    ).all()

    assert matches == [chunk.id]  # stemming: "company" matches "companies"


def test_vector_search_returns_nearest_chunk_within_workspace_only(db: Session) -> None:
    mine, theirs = make_workspace(db), make_workspace(db)
    my_document = make_document(db, mine)
    near = make_chunk(db, my_document, index=0, embedding=unit_vector(0))
    far = make_chunk(db, my_document, index=1, embedding=unit_vector(1))
    # Identical to the query, but in another workspace: must never be returned.
    make_chunk(db, make_document(db, theirs), embedding=unit_vector(0))

    distance = DocumentChunk.embedding.cosine_distance(unit_vector(0))
    results = db.execute(
        select(DocumentChunk.id, distance.label("distance"))
        .where(DocumentChunk.workspace_id == mine.id)
        .order_by(distance)
    ).all()

    assert [row.id for row in results] == [near.id, far.id]
    assert results[0].distance == pytest.approx(0.0)
    assert results[1].distance == pytest.approx(1.0)


def test_chunk_metadata_defaults_to_empty_object(db: Session) -> None:
    chunk = make_chunk(db, make_document(db, make_workspace(db)))
    db.refresh(chunk)
    assert chunk.chunk_metadata == {}


# --- Conversations, messages, citations -------------------------------------------------------


def make_conversation(db: Session) -> tuple[Workspace, Conversation]:
    user = make_user(db)
    workspace = make_workspace(db, user)
    conversation = Conversation(workspace_id=workspace.id, user_id=user.id, title="Revenue")
    db.add(conversation)
    db.flush()
    return workspace, conversation


def test_messages_saved_together_keep_their_order(db: Session) -> None:
    _, conversation = make_conversation(db)
    for role, content in [("user", "Question?"), ("assistant", "Answer [1].")]:
        db.add(Message(conversation_id=conversation.id, role=role, content=content))
        db.flush()  # one INSERT at a time, in the same transaction

    rows = db.execute(
        select(Message.role, Message.created_at)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at)
    ).all()

    assert [row.role for row in rows] == ["user", "assistant"]
    assert rows[0].created_at < rows[1].created_at


def test_message_role_is_validated(db: Session) -> None:
    _, conversation = make_conversation(db)
    db.add(Message(conversation_id=conversation.id, role="system", content="hi"))
    assert_violates(db, "ck_messages_role_valid")


def test_citation_numbers_are_unique_per_message(db: Session) -> None:
    _, conversation = make_conversation(db)
    message = Message(conversation_id=conversation.id, role="assistant", content="A [1].")
    db.add(message)
    db.flush()
    for _ in range(2):
        db.add(
            Citation(
                message_id=message.id,
                citation_number=1,
                document_filename="report.pdf",
                quote="...",
            )
        )
    assert_violates(db, "uq_citations_message_id_citation_number")


def test_citation_survives_document_deletion_as_a_snapshot(db: Session) -> None:
    workspace, conversation = make_conversation(db)
    document = make_document(db, workspace)
    chunk = make_chunk(db, document, content="Revenue grew 12%.")
    message = Message(conversation_id=conversation.id, role="assistant", content="It grew [1].")
    db.add(message)
    db.flush()
    citation = Citation(
        message_id=message.id,
        chunk_id=chunk.id,
        document_id=document.id,
        citation_number=1,
        document_filename=document.filename,
        page_number=1,
        quote=chunk.content,
    )
    db.add(citation)
    db.flush()

    chunk_id = chunk.id
    db.execute(delete(Document).where(Document.id == document.id))
    db.expire_all()  # re-read from the database, not the session's identity map

    assert db.scalar(select(func.count()).where(DocumentChunk.id == chunk_id)) == 0
    assert citation.chunk_id is None
    assert citation.document_id is None
    assert citation.document_filename == "report.pdf"
    assert citation.quote == "Revenue grew 12%."


def test_deleting_a_workspace_removes_everything_in_it(db: Session) -> None:
    workspace, conversation = make_conversation(db)
    document = make_document(db, workspace)
    make_chunk(db, document)
    db.add(Message(conversation_id=conversation.id, role="user", content="Hi"))
    db.flush()
    workspace_id, conversation_id = workspace.id, conversation.id

    db.execute(delete(Workspace).where(Workspace.id == workspace_id))
    db.expire_all()

    for model, column in [
        (WorkspaceMember, WorkspaceMember.workspace_id),
        (Document, Document.workspace_id),
        (DocumentChunk, DocumentChunk.workspace_id),
        (Conversation, Conversation.workspace_id),
    ]:
        assert db.scalar(select(func.count()).select_from(model).where(column == workspace_id)) == 0
    assert db.scalar(select(func.count()).where(Message.conversation_id == conversation_id)) == 0


def test_deleting_a_user_keeps_their_uploads_in_the_workspace(db: Session) -> None:
    owner, uploader = make_user(db), make_user(db)
    workspace = make_workspace(db, owner)
    document = make_document(db, workspace)
    document.uploaded_by_id = uploader.id
    db.flush()

    db.execute(delete(User).where(User.id == uploader.id))
    db.refresh(document)

    assert document.uploaded_by_id is None


# --- Readiness check against a real database --------------------------------------------------


def test_check_database_passes_on_migrated_database(db_engine: Engine) -> None:
    check_database(db_engine, head_revision(), DIMENSIONS)


def test_check_database_reports_pending_migrations(db_engine: Engine) -> None:
    with pytest.raises(HealthCheckError, match="expected 9999; run `alembic upgrade head`"):
        check_database(db_engine, "9999", DIMENSIONS)


def test_check_database_reports_embedding_dimension_mismatch(db_engine: Engine) -> None:
    with pytest.raises(HealthCheckError, match=f"has {DIMENSIONS} dimensions but .* is 1536"):
        check_database(db_engine, head_revision(), 1536)
