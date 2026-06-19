from pydantic import BaseModel


class SettingsResponse(BaseModel):
    history_retention_days: int
    collector_config_generation: int


class SettingsUpdate(BaseModel):
    history_retention_days: int | None = None


class SettingsHistoryItem(BaseModel):
    id: int
    key: str
    value_type: str
    value: object
    changed_at: str
    changed_by_user_id: int | None
    change_reason: str | None
