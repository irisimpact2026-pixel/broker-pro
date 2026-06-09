from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from app.core.config import settings
from app.models.schemas import ALL_DOCUMENTS

_client: AsyncIOMotorClient | None = None


async def connect_db() -> None:
    global _client
    _client = AsyncIOMotorClient(settings.MONGODB_URL)
    await init_beanie(
        database=_client[settings.DATABASE_NAME],
        document_models=ALL_DOCUMENTS,
    )


async def close_db() -> None:
    if _client:
        _client.close()


def get_client() -> AsyncIOMotorClient:
    if _client is None:
        raise RuntimeError("Base de données non initialisée")
    return _client
