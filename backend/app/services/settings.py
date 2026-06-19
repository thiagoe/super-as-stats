from sqlalchemy import text

from app.models.setting import SystemSetting, SystemSettingHistory


DEFAULT_SETTINGS = {
    "history_retention_days": ("integer", {"value": 90}),
    "peer_history_retention_days": ("integer", {"value": 30}),
    "peer_collection_enabled": ("boolean", {"value": False}),
    "collector_config_generation": ("integer", {"value": 1}),
    "ui_default_timezone": ("string", {"value": "UTC"}),
}


def ensure_default_settings(db):
    for key, (value_type, value_json) in DEFAULT_SETTINGS.items():
        current = db.get(SystemSetting, key)
        if current:
            continue
        db.add(SystemSetting(key=key, value_type=value_type, value_json=value_json))


def get_setting_value(db, key: str, fallback):
    setting = db.get(SystemSetting, key)
    if not setting:
        return fallback
    return setting.value_json.get("value", fallback)


def set_setting_value(db, key: str, value_type: str, value, changed_by_user_id=None, reason=None):
    current = db.get(SystemSetting, key)
    before = current.value_json if current else None
    if current is None:
        current = SystemSetting(key=key, value_type=value_type, value_json={"value": value})
        db.add(current)
    else:
        current.value_type = value_type
        current.value_json = {"value": value}
    db.add(
        SystemSettingHistory(
            key=key,
            value_type=value_type,
            value_json={"value": value},
            changed_by_user_id=changed_by_user_id,
            change_reason=reason,
        )
    )
    return before, {"value": value}


def bump_collector_generation(db, changed_by_user_id=None, reason=None):
    result = db.execute(
        text("""
            UPDATE system_setting
            SET value_json = jsonb_set(value_json, '{value}', (COALESCE((value_json->>'value')::int, 1) + 1)::text::jsonb),
                updated_at = now()
            WHERE key = 'collector_config_generation'
            RETURNING (value_json->>'value')::int AS new_gen
        """)
    ).fetchone()
    new_gen = result.new_gen if result else None
    db.add(
        SystemSettingHistory(
            key="collector_config_generation",
            value_type="integer",
            value_json={"value": new_gen},
            changed_by_user_id=changed_by_user_id,
            change_reason=reason or "config change",
        )
    )
    return None, {"value": new_gen}
