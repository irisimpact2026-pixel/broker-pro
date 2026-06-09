import pytest


@pytest.mark.asyncio
async def test_register_success(client):
    resp = await client.post("/api/v1/auth/register", json={
        "email": "new_user@brokerpro.tn",
        "password": "Password123!",
        "prenom": "Nouveau",
        "nom": "Utilisateur",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_register_duplicate(client):
    payload = {
        "email": "dup@brokerpro.tn",
        "password": "Password123!",
        "prenom": "Dup",
        "nom": "User",
    }
    await client.post("/api/v1/auth/register", json=payload)
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_login_success(client):
    await client.post("/api/v1/auth/register", json={
        "email": "login_test@brokerpro.tn",
        "password": "Password123!",
        "prenom": "Test",
        "nom": "Login",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "email": "login_test@brokerpro.tn",
        "password": "Password123!",
    })
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_login_wrong_password(client):
    resp = await client.post("/api/v1/auth/login", json={
        "email": "login_test@brokerpro.tn",
        "password": "wrongpassword",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_authenticated(client, client_token):
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {client_token}"})
    assert resp.status_code == 200
    assert "email" in resp.json()
    assert resp.json()["role"] == "client"


@pytest.mark.asyncio
async def test_me_unauthenticated(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_refresh_token(client):
    reg = await client.post("/api/v1/auth/register", json={
        "email": "refresh_test@brokerpro.tn",
        "password": "Password123!",
        "prenom": "Refresh",
        "nom": "Test",
    })
    refresh_token = reg.json()["refresh_token"]
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    assert "access_token" in resp.json()
