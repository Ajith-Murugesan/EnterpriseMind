from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.permissions import RoleName
from app.db.models import Document, DocumentChunk, Role, User
from app.documents.parsers import DocumentParseError, TextParser, detect_mime_type
from app.documents.storage import LocalDocumentStorage

PASSWORD = "Secure!Password1"


async def _account(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str,
    email: str,
    role: RoleName,
) -> dict[str, str]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        target_role = await session.scalar(select(Role).where(Role.name == role))
        assert user is not None
        assert target_role is not None
        user.role = target_role
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _use_temporary_storage(monkeypatch, tmp_path: Path) -> LocalDocumentStorage:
    storage = LocalDocumentStorage(str(tmp_path / "documents"))
    monkeypatch.setattr(
        "app.api.v1.documents.LocalDocumentStorage",
        lambda: storage,
    )
    return storage


def test_text_detection_and_parsing_reject_binary_content() -> None:
    parsed = TextParser().parse(b"\xef\xbb\xbfHeading\r\n\r\nBody\t text")
    assert parsed.text == "Heading\n\nBody text"
    assert detect_mime_type(".md", b"# Policy\nApproved") == "text/markdown"

    try:
        detect_mime_type(".txt", b"binary\x00content")
    except DocumentParseError as error:
        assert error.code == "mime_mismatch"
    else:
        raise AssertionError("Binary text content should be rejected.")


async def test_upload_process_reprocess_preview_and_delete(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
    tmp_path: Path,
) -> None:
    storage = _use_temporary_storage(monkeypatch, tmp_path)
    owner = await _account(
        client,
        session_factory,
        name="Document Manager",
        email="manager@example.com",
        role=RoleName.MANAGER,
    )
    other = await _account(
        client,
        session_factory,
        name="Document Reader",
        email="reader@example.com",
        role=RoleName.EMPLOYEE,
    )

    upload = await client.post(
        "/api/v1/documents/upload",
        headers=owner,
        files={
            "files": (
                "policy.md",
                b"# Policy\n\nApproved controls apply to all teams.",
                "text/markdown",
            )
        },
    )
    assert upload.status_code == 200
    result = upload.json()["results"][0]
    assert result["accepted"] is True
    document_id = result["document"]["id"]

    hidden = await client.get(f"/api/v1/documents/{document_id}", headers=other)
    assert hidden.status_code == 404

    processed = await client.post(
        f"/api/v1/documents/{document_id}/process",
        headers=owner,
    )
    assert processed.status_code == 200
    assert processed.json()["status"] == "COMPLETED"
    assert processed.json()["chunk_count"] == 1

    preview = await client.get(
        f"/api/v1/documents/{document_id}/preview",
        headers=owner,
    )
    assert preview.status_code == 200
    assert "Approved controls" in preview.json()["text"]

    reprocessed = await client.post(
        f"/api/v1/documents/{document_id}/process",
        headers=owner,
    )
    assert reprocessed.status_code == 200
    assert reprocessed.json()["attempt_number"] == 2
    async with session_factory() as session:
        active_chunks = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.is_active.is_(True),
            )
        )
        document = await session.get(Document, document_id)
        assert document is not None
        original_path = storage._resolve(document.storage_key)
    assert active_chunks == 1
    assert original_path.exists()

    deleted = await client.delete(
        f"/api/v1/documents/{document_id}",
        headers=owner,
    )
    assert deleted.status_code == 200
    assert not original_path.exists()
    missing = await client.get(f"/api/v1/documents/{document_id}", headers=owner)
    assert missing.status_code == 404


async def test_batch_validation_and_replacement_are_atomic(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
    tmp_path: Path,
) -> None:
    _use_temporary_storage(monkeypatch, tmp_path)
    manager = await _account(
        client,
        session_factory,
        name="Replacement Manager",
        email="replacement@example.com",
        role=RoleName.MANAGER,
    )
    batch = await client.post(
        "/api/v1/documents/upload",
        headers=manager,
        files=[
            ("files", ("approved.txt", b"Original policy", "text/plain")),
            ("files", ("fake.pdf", b"not a pdf", "application/pdf")),
            ("files", ("../unsafe.txt", b"unsafe path", "text/plain")),
        ],
    )
    assert batch.status_code == 200
    payload = batch.json()
    assert payload["accepted_count"] == 1
    assert payload["rejected_count"] == 2
    assert {item["error_code"] for item in payload["results"] if not item["accepted"]} == {
        "mime_mismatch",
        "unsafe_filename",
    }

    original_id = payload["results"][0]["document"]["id"]
    await client.post(f"/api/v1/documents/{original_id}/process", headers=manager)
    replacement = await client.post(
        f"/api/v1/documents/{original_id}/replace",
        headers=manager,
        files={"file": ("approved-v2.txt", b"Replacement policy", "text/plain")},
    )
    assert replacement.status_code == 201
    assert replacement.json()["status"] == "COMPLETED"
    assert replacement.json()["version"] == 2
    assert replacement.json()["replaces_document_id"] == original_id
    old_document = await client.get(
        f"/api/v1/documents/{original_id}",
        headers=manager,
    )
    assert old_document.status_code == 404


async def test_shared_collection_manage_access_controls_upload(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
    tmp_path: Path,
) -> None:
    _use_temporary_storage(monkeypatch, tmp_path)
    owner = await _account(
        client,
        session_factory,
        name="Collection Owner",
        email="collection-owner@example.com",
        role=RoleName.MANAGER,
    )
    collaborator = await _account(
        client,
        session_factory,
        name="Collection Collaborator",
        email="collection-collaborator@example.com",
        role=RoleName.MANAGER,
    )
    collection = await client.post(
        "/api/v1/documents/collections",
        headers=owner,
        json={"name": "Policies", "description": "Approved policies"},
    )
    assert collection.status_code == 201
    collection_id = collection.json()["id"]

    hidden_upload = await client.post(
        "/api/v1/documents/upload",
        headers=collaborator,
        data={"collection_id": collection_id},
        files={"files": ("private.txt", b"Private policy", "text/plain")},
    )
    assert hidden_upload.status_code == 404

    shared = await client.put(
        f"/api/v1/documents/collections/{collection_id}/access",
        headers=owner,
        json={
            "email": "collection-collaborator@example.com",
            "permission": "manage",
        },
    )
    assert shared.status_code == 200
    accepted_upload = await client.post(
        "/api/v1/documents/upload",
        headers=collaborator,
        data={"collection_id": collection_id},
        files={"files": ("shared.txt", b"Shared policy", "text/plain")},
    )
    assert accepted_upload.status_code == 200
    assert accepted_upload.json()["accepted_count"] == 1
