from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    # MongoDB
    MONGODB_URL: str = "mongodb://localhost:27017"
    DATABASE_NAME: str = "brokerpro_db"

    # JWT
    JWT_SECRET: str = "dev-secret-key-32-chars-minimum-!!!"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # OpenRouter LLM
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "meta-llama/llama-3.1-8b-instruct"
    OPENROUTER_VISION_MODEL: str = "google/gemini-2.5-pro"

    # Routage d'intention : second niveau LLM quand aucun motif ne reconnaît le
    # message. Désactivable pour un routage 100 % déterministe et hors réseau.
    ROUTAGE_LLM_ACTIVE: bool = True
    ROUTAGE_LLM_TIMEOUT: float = 5.0

    # Google Apps Script
    APPS_SCRIPT_URL: str = ""


    # Uploads
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 5

    # OCR local : chemin du binaire Tesseract s'il n'est pas dans le PATH
    # (ex. C:\Program Files\Tesseract-OCR\tesseract.exe). Vide = PATH.
    TESSERACT_CMD: str = ""

    # CORS
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # Environnement
    ENVIRONMENT: str = "development"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


settings = Settings()
