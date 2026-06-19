from app.models.audit import AuditLog


def add_audit_log(db, user_id, entity_type, entity_id, action, before_data=None, after_data=None):
    db.add(
        AuditLog(
            user_id=user_id,
            entity_type=entity_type,
            entity_id=str(entity_id),
            action=action,
            before_data=before_data,
            after_data=after_data,
        )
    )
