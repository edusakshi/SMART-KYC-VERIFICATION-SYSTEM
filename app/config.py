from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Centralized app configuration, loaded from environment variables / .env."""
    database_url: str = "postgresql://kyc_user:kyc_pass@localhost:5432/kyc_db"
    secret_key: str = "insecure_dev_key_change_me"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    gemini_api_key: str = ""

    # Max upload size for a document image, in bytes (5 MB default)
    max_upload_size_bytes: int = 5 * 1024 * 1024

    class Config:
        env_file = ".env"


settings = Settings()
