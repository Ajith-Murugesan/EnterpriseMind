import math
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.permissions import RoleName
from app.db.models import Role, User
from app.documents.storage import LocalDocumentStorage
from app.embeddings.providers import HashEmbeddingProvider
from app.services.search import rewrite_search_query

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
        user.role_id = target_role.id
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_hash_embeddings_are_deterministic_normalized_and_batched() -> None:
    provider = HashEmbeddingProvider(
        dimension=32,
        model="test-hash",
        version="1",
        normalize=True,
    )
    vectors = await provider.embed_documents(["refund policy", "refund policy"])
    query = await provider.embed_query("refund policy")

    assert vectors[0] == vectors[1] == query
    assert len(query) == 32
    assert math.isclose(
        math.sqrt(sum(value * value for value in query)),
        1,
        rel_tol=1e-6,
    )
    assert rewrite_search_query(
        "What is policy ORD-1024 for delayed shipments",
        enabled=True,
        max_terms=4,
    ) == "policy ORD-1024 for delayed"


async def test_search_is_permission_aware_filterable_and_citation_ready(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
    tmp_path: Path,
) -> None:
    storage = LocalDocumentStorage(str(tmp_path / "documents"))
    monkeypatch.setattr("app.api.v1.documents.LocalDocumentStorage", lambda: storage)
    owner = await _account(
        client,
        session_factory,
        name="Knowledge Manager",
        email="knowledge-manager@example.com",
        role=RoleName.MANAGER,
    )
    reader = await _account(
        client,
        session_factory,
        name="Knowledge Reader",
        email="knowledge-reader@example.com",
        role=RoleName.EMPLOYEE,
    )
    other = await _account(
        client,
        session_factory,
        name="Other Reader",
        email="other-reader@example.com",
        role=RoleName.EMPLOYEE,
    )
    collection = await client.post(
        "/api/v1/documents/collections",
        headers=owner,
        json={"name": "Refund policies", "description": "Approved refund rules"},
    )
    collection_id = collection.json()["id"]
    uploaded = await client.post(
        "/api/v1/documents/upload",
        headers=owner,
        data={"collection_id": collection_id},
        files={
            "files": (
                "refund-policy.md",
                b"# Refund policy\n\nOrders delayed seven days qualify for a full refund.",
                "text/markdown",
            )
        },
    )
    document_id = uploaded.json()["results"][0]["document"]["id"]
    processed = await client.post(
        f"/api/v1/documents/{document_id}/process",
        headers=owner,
    )
    assert processed.json()["status"] == "COMPLETED"

    hidden = await client.post(
        "/api/v1/rag/search",
        headers=other,
        json={"query": "refund for delayed orders", "mode": "hybrid"},
    )
    assert hidden.status_code == 200
    assert hidden.json()["results"] == []

    shared = await client.put(
        f"/api/v1/documents/collections/{collection_id}/access",
        headers=owner,
        json={"email": "knowledge-reader@example.com", "permission": "read"},
    )
    assert shared.status_code == 200
    found = await client.post(
        "/api/v1/rag/search",
        headers=reader,
        json={
            "query": "refund for orders delayed seven days",
            "mode": "hybrid",
            "collection_ids": [collection_id],
            "document_ids": [document_id],
            "min_score": 0,
        },
    )
    assert found.status_code == 200
    result = found.json()["results"][0]
    assert result["document_id"] == document_id
    assert result["filename"] == "refund-policy.md"
    assert result["chunk_index"] == 0
    assert "seven days" in result["content"]
    assert result["metadata"]["filename"] == "refund-policy.md"
    assert 0 <= result["score"] <= 1

    too_many = await client.post(
        "/api/v1/rag/search",
        headers=reader,
        json={"query": "refund", "top_k": 100},
    )
    assert too_many.status_code == 422
    assert too_many.json()["code"] == "search_limit_exceeded"
