"""RAG Knowledge Base, Maintenance Copilot, and Maintenance Logs endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label
from app.core.config import get_settings
from app.database.session import get_db
from app.models.entities import Equipment, KnowledgeDocument, LLMResponse, MaintenanceLog
from app.rag.engine import LLMProviderError, ingest_knowledge_document, query_maintenance_copilot
from app.schemas.common import MessageResponse
from app.schemas.rag_maintenance import (
    CopilotQueryRequest,
    KnowledgeDocumentRead,
    LLMResponseRead,
    MaintenanceLogCreate,
    MaintenanceLogRead,
)
from app.services.audit import record_audit

knowledge_router = APIRouter(prefix="/api/knowledge", tags=["Knowledge & Copilot RAG"])
maintenance_router = APIRouter(prefix="/api/maintenance", tags=["Maintenance Logs"])


@knowledge_router.get("/status")
def get_copilot_status():
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    if provider == "openai":
        configured = bool(settings.openai_api_key)
        provider_name = "OPENAI"
    elif provider == "gemini":
        configured = bool(settings.gemini_api_key)
        provider_name = "GEMINI"
    elif provider == "fallback":
        configured = False
        provider_name = "LOCAL_RETRIEVAL"
    else:
        configured = False
        provider_name = provider.upper()
    return {
        "provider": provider_name,
        "llm_configured": configured,
        "mode": (
            "LLM"
            if configured
            else ("LOCAL_RETRIEVAL" if provider == "fallback" else "CONFIGURATION_REQUIRED")
        ),
    }


@knowledge_router.get("/documents", response_model=list[KnowledgeDocumentRead])
def list_documents(db: Session = Depends(get_db)):
    return db.query(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc()).all()


@knowledge_router.post("/upload", response_model=KnowledgeDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_knowledge_document(
    title: str = Form(...),
    document_type: str = Form(default="MANUAL_SOP"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    settings = get_settings()
    if not file.filename or not any(file.filename.lower().endswith(ext) for ext in (".txt", ".md", ".pdf")):
        raise HTTPException(status_code=400, detail="Only .txt, .md, and .pdf reference documents are supported.")
    raw = await file.read()
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"Document exceeds {settings.max_upload_size_mb} MB limit.")
    try:
        doc = ingest_knowledge_document(
            db=db,
            title=title,
            filename=file.filename,
            content_bytes=raw,
            document_type=document_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    record_audit(db, actor=actor, action="KNOWLEDGE_UPLOAD", entity_type="KnowledgeDocument", entity_id=doc.id)
    db.commit()
    db.refresh(doc)
    return doc


@knowledge_router.post("/query", response_model=LLMResponseRead)
def query_copilot(
    payload: CopilotQueryRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    try:
        res = query_maintenance_copilot(
            db=db,
            query=payload.query,
            equipment_id=payload.equipment_id,
            diagnostic_event_id=payload.diagnostic_event_id,
            top_k=payload.top_k,
        )
    except LLMProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    record_audit(
        db,
        actor=actor,
        action="COPILOT_QUERY",
        entity_type="LLMResponse",
        entity_id=res.id,
        details={"provider_mode": res.provider_mode, "citations": len(res.cited_chunk_ids)},
    )
    db.commit()
    db.refresh(res)
    return res


@knowledge_router.get("/responses", response_model=list[LLMResponseRead])
def list_copilot_responses(limit: int = 20, db: Session = Depends(get_db)):
    return db.query(LLMResponse).order_by(LLMResponse.created_at.desc()).limit(limit).all()


@knowledge_router.post("/responses/{response_id}/approve", response_model=MessageResponse)
def approve_copilot_recommendation(
    response_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    resp = db.query(LLMResponse).filter(LLMResponse.id == response_id).first()
    if not resp:
        raise HTTPException(status_code=404, detail="Copilot response not found")
    resp.human_approved = True
    record_audit(db, actor=actor, action="COPILOT_HUMAN_APPROVE", entity_type="LLMResponse", entity_id=resp.id)
    db.commit()
    return MessageResponse(message="Copilot maintenance guidance approved by human engineer.")


@maintenance_router.get("", response_model=list[MaintenanceLogRead])
def list_maintenance_logs(equipment_id: Optional[int] = None, limit: int = 50, db: Session = Depends(get_db)):
    q = db.query(MaintenanceLog)
    if equipment_id is not None:
        q = q.filter(MaintenanceLog.equipment_id == equipment_id)
    return q.order_by(MaintenanceLog.created_at.desc()).limit(limit).all()


@maintenance_router.post("", response_model=MaintenanceLogRead, status_code=status.HTTP_201_CREATED)
def create_maintenance_log(
    payload: MaintenanceLogCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    if not db.query(Equipment).filter(Equipment.id == payload.equipment_id).first():
        raise HTTPException(status_code=404, detail="Equipment not found")
    log = MaintenanceLog(**payload.model_dump())
    db.add(log)
    db.flush()
    record_audit(db, actor=actor, action="MAINTENANCE_LOG_CREATE", entity_type="MaintenanceLog", entity_id=log.id)
    db.commit()
    db.refresh(log)
    return log
