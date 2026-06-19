from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")

    database_url: str = Field(alias="DATABASE_URL")
    config_poll_interval_seconds: int = Field(default=30, alias="CONFIG_POLL_INTERVAL_SECONDS")
    collector_state_file: str = Field(default="/var/lib/as-stats/collector-state.json", alias="COLLECTOR_STATE_FILE")
    bucket_interval_minutes: int = Field(default=5, alias="BUCKET_INTERVAL_MINUTES")
    queue_maxsize: int = Field(default=10000, alias="QUEUE_MAXSIZE")
    flush_batch_size: int = Field(default=5000, alias="FLUSH_BATCH_SIZE")
    graceful_shutdown_timeout_seconds: int = Field(default=30, alias="GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS")
    health_port: int = Field(default=8080, alias="COLLECTOR_HEALTH_PORT")
    clickhouse_host: str = Field(default="127.0.0.1", alias="CLICKHOUSE_HOST")
    clickhouse_port: int = Field(default=8123, alias="CLICKHOUSE_PORT")
    clickhouse_database: str = Field(default="as_stats", alias="CLICKHOUSE_DATABASE")
    clickhouse_user: str = Field(default="default", alias="CLICKHOUSE_USER")
    clickhouse_password: str = Field(default="", alias="CLICKHOUSE_PASSWORD")


@lru_cache
def get_settings() -> Settings:
    return Settings()
