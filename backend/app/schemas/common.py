"""Shared Pydantic schemas and response wrappers."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str
    detail: Optional[dict[str, Any]] = None


class AuditLogRead(ORMModel):
    id: int
    actor: str
    action: str
    entity_type: str
    entity_id: Optional[str]
    details: dict[str, Any]
    created_at: datetime
