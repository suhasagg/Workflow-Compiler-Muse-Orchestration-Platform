from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    env: str = "dev"
    database_url: str = "postgresql+asyncpg://workflow:workflow@localhost:5432/workflow"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    connector_gateway_url: str = "http://localhost:8080"
    max_parallel_nodes: int = 16
    node_timeout_seconds: float = 30.0
    max_node_attempts: int = 3
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
settings = Settings()
