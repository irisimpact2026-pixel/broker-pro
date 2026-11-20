import asyncio
import os

# Routage déterministe et hors réseau pendant les tests : sans cela, un message
# sans motif reconnu (« Test historique ») déclencherait un vrai appel OpenRouter
# dès qu'une clé est présente dans .env — le mock de call_llm ne couvre pas le
# second niveau de routage. Doit précéder l'import de app.* (settings est
# instancié à l'import ; une variable d'environnement prime sur .env).
os.environ["ROUTAGE_LLM_ACTIVE"] = "false"

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient

from app.main import app
from app.models.schemas import ALL_DOCUMENTS


TEST_DB = "brokerpro_test"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def init_test_db():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    await init_beanie(database=client[TEST_DB], document_models=ALL_DOCUMENTS)
    yield
    await client.drop_database(TEST_DB)
    client.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def admin_token(client):
    resp = await client.post("/api/v1/auth/login", json={
        "email": "admin@brokerpro.tn",
        "password": "Admin2024!"
    })
    if resp.status_code == 401:
        await client.post("/api/v1/auth/register", json={
            "email": "admin@brokerpro.tn",
            "password": "Admin2024!",
            "prenom": "Admin",
            "nom": "BrokerPro",
        })
        resp = await client.post("/api/v1/auth/login", json={
            "email": "admin@brokerpro.tn",
            "password": "Admin2024!"
        })
    return resp.json()["access_token"]


@pytest_asyncio.fixture
async def client_token(client):
    await client.post("/api/v1/auth/register", json={
        "email": "testclient@brokerpro.tn",
        "password": "TestClient2024!",
        "prenom": "Test",
        "nom": "Client",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "email": "testclient@brokerpro.tn",
        "password": "TestClient2024!"
    })
    return resp.json()["access_token"]
