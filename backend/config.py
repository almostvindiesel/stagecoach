from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)

    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = "http://localhost:8000/api/auth/callback"
    anthropic_api_key: str = ""
    redis_url: str = "redis://localhost:6379"
    session_secret: str = "dev-secret-change-in-production"
    session_ttl_seconds: int = 3600


settings = Settings()
