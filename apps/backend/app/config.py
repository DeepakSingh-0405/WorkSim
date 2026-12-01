from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    frontend_origin: str = "http://localhost:3000"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    gemini_api_key: str = ""
    litellm_gemini_model: str = "gemini/gemini-3.8-flash"
    ai_timeout_seconds: float = 20.0
    vercel_token: str = ""
    vercel_team_id: str = ""
    vercel_project_id: str = ""
    sandbox_timeout_seconds: int = 30

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def ai_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def sandbox_configured(self) -> bool:
        return bool(
            self.vercel_token.strip()
            and self.vercel_team_id.strip()
            and self.vercel_project_id.strip()
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
