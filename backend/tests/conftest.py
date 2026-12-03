import asyncio
import os

# Routage déterministe et hors réseau pendant les tests : sans cela, un message
# sans motif reconnu (« Test historique ») déclencherait un vrai appel OpenRouter
# dès qu'une clé est présente dans .env — le mock de call_llm ne couvre pas le
# second niveau de routage. Doit précéder l'import de app.* (settings est
# instancié à l'import ; une variable d'environnement prime sur .env).
os.environ["ROUTAGE_LLM_ACTIVE"] = "false"
# Aucun test ne doit joindre le vrai LLM : la clé de .env est masquée (une variable
# d'environnement, même vide, prime sur .env) et le garde ci-dessous fait échouer
# tout test qui tenterait malgré tout une requête vers OpenRouter.
os.environ["OPENROUTER_API_KEY"] = ""

import httpx
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient

from app.main import app
from app.models.schemas import ALL_DOCUMENTS


TEST_DB = "brokerpro_test"


def pytest_collection_modifyitems(items):
    """Une seule boucle asyncio pour toute la session.

    Le client Motor créé par `init_test_db` est attaché à la boucle de session ;
    un test exécuté sur sa propre boucle (défaut de pytest-asyncio) échoue avec
    « attached to a different loop ». On place donc tous les tests async sur la
    boucle de session (fixtures : `asyncio_default_fixture_loop_scope` de pytest.ini).
    """
    marqueur = pytest.mark.asyncio(loop_scope="session")
    for item in items:
        if pytest_asyncio.is_async_test(item):
            item.add_marker(marqueur, append=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def init_test_db():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    await init_beanie(database=client[TEST_DB], document_models=ALL_DOCUMENTS)
    yield
    await client.drop_database(TEST_DB)
    client.close()


@pytest.fixture(autouse=True)
def interdire_appels_llm(monkeypatch):
    """Échoue si le test envoie une requête à OpenRouter (mock oublié ou mal ciblé).

    L'exception levée peut être absorbée par l'application (réponse de repli) :
    c'est la liste des tentatives, vérifiée en fin de test, qui fait foi."""
    from urllib.parse import urlparse
    from app.core.config import settings

    hote_llm = urlparse(settings.OPENROUTER_BASE_URL).hostname or "openrouter.ai"
    tentatives = []
    envoi_async, envoi_sync = httpx.AsyncClient.send, httpx.Client.send

    def verifier(request):
        if request.url.host == hote_llm:
            tentatives.append(str(request.url))
            raise httpx.ConnectError("appel au LLM interdit pendant les tests", request=request)

    async def send_async(self, request, *args, **kwargs):
        verifier(request)
        return await envoi_async(self, request, *args, **kwargs)

    def send_sync(self, request, *args, **kwargs):
        verifier(request)
        return envoi_sync(self, request, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "send", send_async)
    monkeypatch.setattr(httpx.Client, "send", send_sync)
    yield
    assert not tentatives, f"le test a tenté d'appeler le vrai LLM : {tentatives}"


@pytest.fixture(autouse=True)
def reinitialiser_limiteur():
    """Chaque test repart d'un quota vierge : tous les tests partagent la même
    adresse client, et le limiteur de /auth (10/minute) est épuisé dès le
    11e login de la session."""
    from app.api.v1.auth import limiter
    limiter.reset()
    yield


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
        # /auth/register crée toujours un client : le rôle admin est attribué en base,
        # comme le fait l'administration (aucune route publique ne crée d'admin).
        from app.models.schemas import User
        admin = await User.find_one(User.email == "admin@brokerpro.tn")
        admin.role = "admin"
        await admin.save()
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
