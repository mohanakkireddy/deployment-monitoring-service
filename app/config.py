from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""
    
    # App settings
    app_name: str = "Deployment Monitoring Service"
    debug: bool = False
    
    # GitHub settings
    github_token: str = ""  # Personal Access Token with repo scope
    github_api_url: str = "https://api.github.com"
    
    # Azure OpenAI settings
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_deployment: str = "gpt-4"  # Your deployment name
    azure_openai_api_version: str = "2024-02-15-preview"
    
    # Teams webhook
    teams_webhook_url: str = ""
    
    # CORS settings (for dashboard)
    cors_origins: list[str] = ["http://localhost:4200", "https://mohanakkireddy.github.io"]
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()

