import logging

from sqlalchemy import text

LOGGER = logging.getLogger("as_stats.db")

# Indexes on config/audit tables (idempotent)
_INDEX_DDL = """
CREATE INDEX IF NOT EXISTS idx_as_info_cache_expires
    ON as_info_cache (expires_at);

CREATE INDEX IF NOT EXISTS idx_audit_log_entity
    ON audit_log (entity_type, entity_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_log_user
    ON audit_log (user_id, created_at DESC);
"""

# In-place schema migrations — add new blocks here as needed
_SCHEMA_MIGRATIONS = """
DO $$
BEGIN
    -- Migrate refresh_token_expires_at from varchar to timestamptz
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'user_account'
          AND column_name = 'refresh_token_expires_at'
          AND data_type = 'character varying'
    ) THEN
        ALTER TABLE user_account
        ALTER COLUMN refresh_token_expires_at TYPE timestamptz
        USING refresh_token_expires_at::timestamptz;
    END IF;
END
$$;

-- per-link fixed peer ASN (transit links)
ALTER TABLE monitored_link ADD COLUMN IF NOT EXISTS peer_asn bigint;
"""


def apply_timescale_setup(engine) -> None:
    with engine.connect() as conn:
        conn.execute(text(_INDEX_DDL))
        conn.execute(text(_SCHEMA_MIGRATIONS))
        conn.commit()
    LOGGER.info("postgresql index and migration setup complete")
