from http.cookies import SimpleCookie

from httpx import AsyncClient


def _refresh_cookie(response_headers: str) -> str:
    cookie = SimpleCookie()
    cookie.load(response_headers)
    return cookie["enterprisemind_refresh"].value


async def _register(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "  Ada   Lovelace ",
            "email": "ADA@Example.com",
            "password": "Secure!Password1",
        },
    )
    assert response.status_code == 201


async def _login(client: AsyncClient) -> tuple[str, str]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "ada@example.com", "password": "Secure!Password1"},
    )
    assert response.status_code == 200
    return response.json()["access_token"], _refresh_cookie(response.headers["set-cookie"])


async def test_register_normalizes_account_and_rejects_duplicate(client: AsyncClient) -> None:
    await _register(client)

    duplicate = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ada Again",
            "email": "ada@example.com",
            "password": "Secure!Password1",
        },
    )

    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "email_already_registered"


async def test_registration_enforces_password_policy(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ada Lovelace",
            "email": "ada@example.com",
            "password": "not-strong-enough",
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


async def test_login_current_user_refresh_and_logout(client: AsyncClient) -> None:
    await _register(client)
    access_token, old_refresh = await _login(client)

    current = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert current.status_code == 200
    assert current.json()["email"] == "ada@example.com"
    assert current.json()["role"] == "EMPLOYEE"
    assert current.json()["permissions"] == [
        "agent:execute",
        "document:read",
        "tool:execute",
    ]

    refreshed = await client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    new_refresh = _refresh_cookie(refreshed.headers["set-cookie"])
    assert new_refresh != old_refresh

    logged_out = await client.post("/api/v1/auth/logout")
    assert logged_out.status_code == 200

    access_rejected = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"},
    )
    assert access_rejected.status_code == 401

    rejected = await client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"enterprisemind_refresh={new_refresh}"},
    )
    assert rejected.status_code == 401
    assert rejected.json()["code"] == "invalid_refresh_token"


async def test_refresh_replay_revokes_rotated_token_family(client: AsyncClient) -> None:
    await _register(client)
    _, old_refresh = await _login(client)

    rotated = await client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200
    new_refresh = _refresh_cookie(rotated.headers["set-cookie"])

    replay = await client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"enterprisemind_refresh={old_refresh}"},
    )
    assert replay.status_code == 401

    family_rejected = await client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"enterprisemind_refresh={new_refresh}"},
    )
    assert family_rejected.status_code == 401


async def test_invalid_credentials_are_safe(client: AsyncClient) -> None:
    await _register(client)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "ada@example.com", "password": "WrongPassword!1"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"
    assert response.json()["detail"] == "The email or password is incorrect."
