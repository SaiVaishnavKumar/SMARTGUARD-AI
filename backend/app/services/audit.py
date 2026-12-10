"""Audit logging helper for recording all critical system and user actions."""

from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.entities import AuditLog


def record_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str | int] = None,
    details: Optional[dict[str, Any]] = None,
) -> AuditLog:
    """Persist an audit log entry inside the current database transaction."""
    entry = AuditLog(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry
