"""Evidence-Grounded RAG Maintenance Copilot with local vector search and strict guardrails."""

from __future__ import annotations

import hashlib
import io
import math
import re
from typing import Any, Optional

import httpx
import numpy as np
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    DiagnosticEvent,
    Equipment,
    KnowledgeDocument,
    LLMResponse,
    RetrievedDocumentChunk,
)

EMBED_DIM = 192
MIN_SIMILARITY_THRESHOLD = 0.14


class LLMProviderError(RuntimeError):
    """Raised when a configured LLM provider cannot return a usable response."""


def compute_local_embedding(text: str) -> list[float]:
    """Deterministic local feature-hashed word + bigram unit-norm embedding (zero external API required)."""
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    if not tokens:
        return [0.0] * EMBED_DIM
    vec = np.zeros(EMBED_DIM, dtype=float)
    grams = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
    for g in grams:
        digest = hashlib.blake2b(g.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % EMBED_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return [round(float(x), 6) for x in vec]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=float)
    vb = np.asarray(b, dtype=float)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-12:
        return 0.0
    return float(np.dot(va, vb) / denom)


def _extract_pages_from_bytes(content_bytes: bytes, filename: str) -> list[tuple[int, str]]:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content_bytes))
        pages: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append((idx, txt))
        return pages
    text = content_bytes.decode("utf-8", errors="replace").strip()
    return [(1, text)] if text else []


def _chunk_text_preserving_sections(pages: list[tuple[int, str]], chunk_size: int = 520, overlap: int = 80) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    current_section = "General"
    for page_num, page_text in pages:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page_text) if p.strip()]
        buffer = ""
        for para in paragraphs:
            first_line = para.splitlines()[0].strip()
            if first_line.startswith("#") or (len(first_line) < 70 and first_line.endswith(":")):
                current_section = first_line.lstrip("#").strip(" :")
            if len(buffer) + len(para) + 1 <= chunk_size:
                buffer = f"{buffer}\n{para}".strip()
            else:
                if buffer:
                    chunks.append({"page": page_num, "section": current_section, "content": buffer})
                if len(para) > chunk_size:
                    start = 0
                    while start < len(para):
                        part = para[start : start + chunk_size]
                        chunks.append({"page": page_num, "section": current_section, "content": part})
                        start += max(chunk_size - overlap, 100)
                    buffer = ""
                else:
                    buffer = para
        if buffer:
            chunks.append({"page": page_num, "section": current_section, "content": buffer})
    return chunks


def ingest_knowledge_document(
    db: Session,
    title: str,
    filename: str,
    content_bytes: bytes,
    document_type: str = "MANUAL_SOP",
) -> KnowledgeDocument:
    """Ingest an untrusted reference manual/SOP, chunk it, and store vector embeddings."""
    pages = _extract_pages_from_bytes(content_bytes, filename)
    if not pages:
        raise ValueError("Uploaded document contains no extractable text.")

    raw_chunks = _chunk_text_preserving_sections(pages)
    doc = KnowledgeDocument(
        title=title,
        filename=filename,
        document_type=document_type,
        is_approved=True,
        chunk_count=len(raw_chunks),
        metadata_info={"page_count": len(pages), "untrusted_reference_notice": True},
    )
    db.add(doc)
    db.flush()

    for idx, ch in enumerate(raw_chunks):
        emb = compute_local_embedding(f"{title} {ch['section']} {ch['content']}")
        db.add(
            RetrievedDocumentChunk(
                document_id=doc.id,
                chunk_index=idx,
                section_title=ch["section"][:200],
                page_number=ch["page"],
                content=ch["content"],
                embedding=emb,
            )
        )
    db.flush()
    return doc


def retrieve_relevant_chunks(db: Session, query: str, top_k: int = 4) -> list[dict[str, Any]]:
    """Retrieve top-K chunks via hybrid cosine embedding + keyword overlap."""
    q_emb = compute_local_embedding(query)
    q_terms = set(re.findall(r"[a-z0-9_]+", query.lower()))

    rows = (
        db.query(RetrievedDocumentChunk, KnowledgeDocument)
        .join(KnowledgeDocument, RetrievedDocumentChunk.document_id == KnowledgeDocument.id)
        .filter(KnowledgeDocument.is_approved.is_(True))
        .all()
    )

    scored: list[dict[str, Any]] = []
    for chunk, doc in rows:
        cos = _cosine_similarity(q_emb, chunk.embedding)
        c_terms = set(re.findall(r"[a-z0-9_]+", f"{doc.title} {chunk.section_title} {chunk.content}".lower()))
        overlap = len(q_terms & c_terms) / max(len(q_terms), 1)
        score = round(0.65 * cos + 0.35 * overlap, 4)
        if score >= MIN_SIMILARITY_THRESHOLD:
            scored.append({
                "chunk_obj": chunk,
                "chunk_id": chunk.id,
                "document_id": doc.id,
                "document_title": doc.title,
                "section_title": chunk.section_title,
                "page_number": chunk.page_number,
                "similarity_score": score,
                "excerpt": chunk.content,
            })

    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    top = scored[:top_k]
    for item in top:
        ch = item.pop("chunk_obj")
        ch.retrieval_count += 1
        ch.last_similarity_score = item["similarity_score"]
    db.flush()
    return top


def _call_optional_llm(prompt: str) -> Optional[tuple[str, str]]:
    """Call a configured provider; return None only when local retrieval is selected."""
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    if provider == "fallback":
        return None
    provider_name = provider.upper()

    system_prompt = (
        "You are SMARTGUARD AI Maintenance Copilot. Use only the diagnostic evidence and approved excerpts "
        "provided in the user message. Explain uncertainty, cite excerpt labels when making claims, and never "
        "invent torque values, service intervals, safety limits, specifications, or repair steps. Never execute "
        "motor commands. If evidence is insufficient, say so and require a qualified human review."
    )

    try:
        if provider == "openai":
            if not settings.openai_api_key:
                raise LLMProviderError("OpenAI is selected but OPENAI_API_KEY is not configured on the backend.")
            response = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.openai_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                },
                timeout=15.0,
            )
        elif provider == "gemini":
            if not settings.gemini_api_key:
                raise LLMProviderError("Gemini is selected but GEMINI_API_KEY is not configured on the backend.")
            response = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent",
                headers={
                    "x-goog-api-key": settings.gemini_api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.1},
                },
                timeout=15.0,
            )
        else:
            raise LLMProviderError(
                f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. Choose fallback, openai, or gemini."
            )
    except httpx.TimeoutException as exc:
        raise LLMProviderError(f"{provider_name} request timed out.") from exc
    except httpx.RequestError as exc:
        raise LLMProviderError(f"Could not connect to {provider_name}.") from exc

    if response.status_code != 200:
        raise LLMProviderError(
            f"{provider_name} returned HTTP {response.status_code}. Check the backend API key, model name, and provider quota."
        )

    try:
        body = response.json()
        if provider_name == "OPENAI":
            text = body["choices"][0]["message"]["content"]
        else:
            text = "".join(
                part.get("text", "")
                for part in body["candidates"][0]["content"]["parts"]
                if isinstance(part.get("text"), str)
            )
    except (AttributeError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMProviderError(f"{provider_name} returned an unrecognized response format.") from exc

    if not isinstance(text, str) or not text.strip():
        raise LLMProviderError(f"{provider_name} returned an empty response.")
    return provider_name, text.strip()


def query_maintenance_copilot(
    db: Session,
    query: str,
    equipment_id: Optional[int] = None,
    diagnostic_event_id: Optional[int] = None,
    top_k: int = 4,
) -> LLMResponse:
    """Run evidence-grounded RAG Maintenance Copilot with deterministic fallback and guardrails."""
    equipment = db.query(Equipment).filter(Equipment.id == equipment_id).first() if equipment_id else None
    diag: Optional[DiagnosticEvent] = None
    if diagnostic_event_id:
        diag = db.query(DiagnosticEvent).filter(DiagnosticEvent.id == diagnostic_event_id).first()
    elif equipment:
        diag = (
            db.query(DiagnosticEvent)
            .filter(DiagnosticEvent.equipment_id == equipment.id)
            .order_by(DiagnosticEvent.created_at.desc())
            .first()
        )

    evidence_parts: list[str] = []
    if equipment:
        evidence_parts.append(
            f"Equipment {equipment.equipment_code} ({equipment.name}, {equipment.equipment_type}): "
            f"Operating={equipment.operating_status}, Health={equipment.health_status}, SensorTrust={equipment.trust_status}."
        )
    if diag:
        evidence_parts.append(
            f"Latest Diagnostic ({diag.policy_mode}): outcome={diag.outcome}, category={diag.distinction_category}. {diag.summary}"
        )
        if diag.sensor_fault_reasons:
            evidence_parts.append("Sensor Fault Reasons: " + "; ".join(diag.sensor_fault_reasons))

    observed_evidence = " ".join(evidence_parts) if evidence_parts else "No active diagnostic event selected; answering from knowledge base query."

    # Enrich retrieval query with diagnostic context
    retrieval_query = query
    if diag and diag.sensor_fault_reasons:
        retrieval_query += " " + " ".join(diag.sensor_fault_reasons)
    elif diag:
        retrieval_query += f" {diag.distinction_category} {diag.outcome}"

    citations = retrieve_relevant_chunks(db, retrieval_query, top_k=top_k)

    if not citations:
        structured = {
            "observed_evidence": observed_evidence,
            "possible_interpretation": (
                "The approved knowledge base does not contain enough evidence matching this query to support a grounded interpretation."
            ),
            "recommended_inspection": (
                "Do not perform unverified repairs. Consult the OEM equipment manual or upload the relevant approved SOP document before acting."
            ),
            "supporting_documents": [],
            "uncertainty": "High uncertainty: zero knowledge base passages exceeded the minimum relevance threshold.",
            "human_review_required": "MANDATORY — Qualified maintenance engineer sign-off required prior to any physical inspection or intervention.",
        }
        provider_mode = "FALLBACK_RETRIEVAL_ABSTAIN"
    else:
        combined_excerpts = "\n".join(
            f"[{c['document_title']} | {c['section_title']} | p.{c['page_number']}] {c['excerpt']}"
            for c in citations
        )
        llm_out = _call_optional_llm(
            f"Evidence:\n{observed_evidence}\n\nQuestion:\n{query}\n\nApproved Excerpts:\n{combined_excerpts}"
        )
        if llm_out:
            provider_mode, raw_llm_text = llm_out
            possible_interp = raw_llm_text
            rec_insp = "Follow only the verified inspection steps cited in Supporting Documents above."
        else:
            provider_mode = "FALLBACK_RETRIEVAL"
            # Deterministic extractive synthesis strictly from retrieved SOP sentences (no invented specs)
            lead = citations[0]
            action_lines = [
                line.strip(" -•*")
                for c in citations
                for line in c["excerpt"].splitlines()
                if any(kw in line.lower() for kw in ("inspect", "check", "verify", "clean", "calibrate", "measure", "replace", "sensor", "bearing", "wiring"))
            ]
            unique_actions = list(dict.fromkeys(action_lines))[:4]
            possible_interp = (
                f"Evidence-grounded summary (local retrieval mode, no external LLM key configured): "
                f"Based on '{lead['document_title']}' (Section: {lead['section_title']}, p.{lead['page_number']}), "
                f"{lead['excerpt'][:320]}"
            )
            rec_insp = (
                " • ".join(unique_actions)
                if unique_actions
                else f"Review '{lead['document_title']}' ({lead['section_title']}, p.{lead['page_number']}) with a qualified technician."
            )

        structured = {
            "observed_evidence": observed_evidence,
            "possible_interpretation": possible_interp,
            "recommended_inspection": rec_insp,
            "supporting_documents": citations,
            "uncertainty": (
                "Moderate — Recommendations are bounded strictly to retrieved manual passages and current sensor trust state. "
                "No unprinted torque values, service intervals, or safety limits are inferred."
            ),
            "human_review_required": "YES — Human approval is required before any maintenance or equipment shutdown action.",
        }

    resp_row = LLMResponse(
        equipment_id=equipment_id,
        diagnostic_event_id=diag.id if diag else None,
        query=query,
        provider_mode=provider_mode,
        structured_response=structured,
        cited_chunk_ids=[c["chunk_id"] for c in citations],
        human_review_required=True,
        human_approved=False,
    )
    db.add(resp_row)
    db.flush()
    return resp_row
