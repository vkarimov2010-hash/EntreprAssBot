"""Admin API routes for document management."""

import difflib
import logging
import os
import re
import tempfile
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Header, UploadFile, Form, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.database import get_db
from app.models import Document, Chunk, Setting
from app.services.document_processor import process_document, ALLOWED_EXTENSIONS
from app.services.qdrant_client import (
    add_document_chunks,
    delete_document_chunks,
    update_document_active_status,
    search_similar,
)
from app.services.llm_client import generate_response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


class DocumentResponse(BaseModel):
    id: str
    filename: str
    title: str
    folder: Optional[str]
    date: Optional[str]
    number: Optional[str]
    category: Optional[str]
    tags: List[str]
    is_active: bool
    created_at: str
    chunk_count: int

    class Config:
        from_attributes = True


class SimilarDocumentsResponse(BaseModel):
    similar: List[dict]
    message: str


class UploadResponse(BaseModel):
    id: str
    title: str
    chunks_count: int
    message: str


@router.get("/folders")
def list_folders(db: Session = Depends(get_db)):
    """List distinct folder names."""
    rows = db.query(Document.folder).filter(Document.folder.isnot(None)).distinct().all()
    return [r[0] for r in rows if r[0]]


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    """List distinct category names."""
    rows = db.query(Document.category).filter(Document.category.isnot(None)).distinct().all()
    return sorted(r[0] for r in rows if r[0])


@router.get("/tags")
def list_tags(db: Session = Depends(get_db)):
    """List distinct tags from all documents."""
    docs = db.query(Document).filter(Document.tags.isnot(None)).all()
    tags = set()
    for d in docs:
        if d.tags:
            tags.update(t.strip() for t in d.tags if t and t.strip())
    return sorted(tags)


@router.get("/documents/check-similar", response_model=SimilarDocumentsResponse)
def check_similar_filename(
    filename: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    """Check if documents with similar filename already exist."""
    if not filename or not filename.strip():
        return SimilarDocumentsResponse(similar=[], message="")
    filename = filename.strip().lower()
    base_name = os.path.splitext(filename)[0]
    existing = db.query(Document).all()
    similar = []
    for d in existing:
        existing_fn = (d.filename or "").lower()
        existing_base = os.path.splitext(existing_fn)[0]
        if existing_fn == filename:
            similar.append({"filename": d.filename, "title": d.title, "match": "exact"})
        elif base_name == existing_base:
            similar.append({"filename": d.filename, "title": d.title, "match": "same_base"})
        elif difflib.SequenceMatcher(None, filename, existing_fn).ratio() >= 0.8:
            similar.append({"filename": d.filename, "title": d.title, "match": "similar"})
    msg = f"Найдено {len(similar)} похожих документов" if similar else ""
    return SimilarDocumentsResponse(similar=similar, message=msg)


def _parse_date_dd_mm_yyyy(value: Optional[str]) -> Optional[str]:
    """Parse DD.MM.YYYY or DD/MM/YYYY to normalized DD.MM.YYYY."""
    if not value or not value.strip():
        return None
    value = value.strip()
    m = re.match(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", value)
    if m:
        d, mth, y = m.groups()
        return f"{int(d):02d}.{int(mth):02d}.{y}"
    return value


@router.post("/documents/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = ...,
    title: Optional[str] = Form(None),
    folder: Optional[str] = Form(None),
    date: Optional[str] = Form(None),
    number: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Upload and process a document (PDF/DOCX/TXT)."""
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        chunks = process_document(tmp_path)
        if not chunks:
            raise HTTPException(status_code=400, detail="Could not extract text from document")

        doc_id = uuid.uuid4()
        doc_title = title or (file.filename or "Без названия")
        doc_tags = [t.strip() for t in (tags or "").split(",") if t.strip()]
        doc_date = _parse_date_dd_mm_yyyy(date)

        # Save to PostgreSQL
        doc = Document(
            id=doc_id,
            filename=file.filename or "unknown",
            title=doc_title,
            folder=folder.strip() if folder and folder.strip() else None,
            date=doc_date,
            number=number,
            category=category.strip() if category and category.strip() else None,
            tags=doc_tags,
            is_active=True,
        )
        db.add(doc)

        # Save chunks to PostgreSQL
        for i, chunk_text in enumerate(chunks):
            chunk = Chunk(
                document_id=doc_id,
                chunk_index=i,
                content=chunk_text,
            )
            db.add(chunk)

        # Add to Qdrant first (may fail), then commit
        count = add_document_chunks(str(doc_id), chunks, is_active=True)
        db.commit()
        logger.info("Uploaded document %s with %d chunks", doc_id, count)

        return UploadResponse(
            id=str(doc_id),
            title=doc_title,
            chunks_count=count,
            message="Документ успешно загружен и обработан",
        )
    except Exception:
        db.rollback()
        raise
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.get("/documents", response_model=List[DocumentResponse])
def list_documents(
    is_active: Optional[bool] = None,
    folder: Optional[str] = Query(None, description="Filter by folder"),
    category: Optional[str] = Query(None, description="Filter by category"),
    tags: Optional[str] = Query(None, description="Filter by tags (comma-separated, match any)"),
    db: Session = Depends(get_db),
):
    """List documents with optional filters."""
    q = db.query(Document)
    if is_active is not None:
        q = q.filter(Document.is_active == is_active)
    if folder is not None:
        if folder == "":
            q = q.filter(Document.folder.is_(None))
        else:
            q = q.filter(Document.folder == folder)
    if category is not None:
        if category == "":
            q = q.filter(Document.category.is_(None))
        else:
            q = q.filter(Document.category == category)
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        if tag_list:
            q = q.filter(Document.tags.overlap(tag_list))
    docs = q.order_by(Document.folder, Document.created_at.desc()).all()

    return [
        DocumentResponse(
            id=str(d.id),
            filename=d.filename,
            title=d.title,
            folder=d.folder,
            date=d.date,
            number=d.number,
            category=d.category,
            tags=d.tags or [],
            is_active=d.is_active,
            created_at=d.created_at.isoformat() if d.created_at else "",
            chunk_count=len(d.chunks),
        )
        for d in docs
    ]


class FolderUpdate(BaseModel):
    folder: Optional[str] = None


@router.patch("/documents/{doc_id}/folder")
def update_document_folder(
    doc_id: str,
    body: FolderUpdate,
    db: Session = Depends(get_db),
):
    """Set or clear document folder."""
    doc = db.query(Document).filter(Document.id == uuid.UUID(doc_id)).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.folder = body.folder.strip() if body.folder and body.folder.strip() else None
    db.commit()
    return {"id": doc_id, "folder": doc.folder}


@router.patch("/documents/{doc_id}/toggle")
def toggle_document(doc_id: str, db: Session = Depends(get_db)):
    """Toggle document active status."""
    doc = db.query(Document).filter(Document.id == uuid.UUID(doc_id)).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.is_active = not doc.is_active
    db.commit()
    update_document_active_status(doc_id, doc.is_active)
    return {"id": doc_id, "is_active": doc.is_active}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    """Delete document from PostgreSQL and Qdrant."""
    doc = db.query(Document).filter(Document.id == uuid.UUID(doc_id)).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    delete_document_chunks(doc_id)
    db.delete(doc)
    db.commit()
    return {"message": "Document deleted"}


class WebhookUpdate(BaseModel):
    """Request body for webhook update."""
    url: str


class WebhookStatus(BaseModel):
    """Current webhook status."""
    url: str | None
    message: str


@router.put("/webhook", response_model=WebhookStatus)
async def update_webhook(body: WebhookUpdate):
    """Update Telegram webhook URL without restarting the container.
    Useful when ngrok gives a new URL on each start.
    Example: curl -X PUT http://localhost:8000/admin/webhook -H 'Content-Type: application/json' -d '{\"url\": \"https://xxx.ngrok-free.app\"}'
    """
    from app.core.config import get_settings
    settings = get_settings()
    if not settings.BOT_TOKEN:
        raise HTTPException(status_code=503, detail="BOT_TOKEN not set")
    url = body.url.strip().rstrip("/")
    if not url.startswith("https://"):
        raise HTTPException(status_code=400, detail="URL must start with https://")
    if not url.endswith("/webhook"):
        url = f"{url}/webhook"
    try:
        from aiogram import Bot
        bot = Bot(token=settings.BOT_TOKEN)
        await bot.set_webhook(url)
        await bot.session.close()
        logger.info("Webhook updated: %s", url)
        return WebhookStatus(url=url, message="Webhook updated successfully")
    except Exception as e:
        logger.warning("Could not set webhook: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/webhook", response_model=WebhookStatus)
async def get_webhook_status():
    """Get current webhook info from Telegram."""
    from app.core.config import get_settings
    settings = get_settings()
    if not settings.BOT_TOKEN:
        raise HTTPException(status_code=503, detail="BOT_TOKEN not set")
    try:
        from aiogram import Bot
        bot = Bot(token=settings.BOT_TOKEN)
        info = await bot.get_webhook_info()
        await bot.session.close()
        url = info.url or None
        return WebhookStatus(
            url=url,
            message=f"Pending updates: {info.pending_update_count}" if url else "Webhook not set",
        )
    except Exception as e:
        logger.warning("Could not get webhook info: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


def _verify_sysadmin_password(x_admin_password: Optional[str] = Header(None, alias="X-Admin-Password")):
    """Verify sysadmin password from header."""
    settings = get_settings()
    if not settings.SYSADMIN_PASSWORD:
        raise HTTPException(status_code=404, detail="Sysadmin tab is not enabled")
    if not x_admin_password or x_admin_password != settings.SYSADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid password")


def _get_setting(db: Session, key: str) -> Optional[str]:
    row = db.query(Setting).filter(Setting.key == key).first()
    return row.value if row else None


def _set_setting(db: Session, key: str, value: Optional[str]):
    row = db.query(Setting).filter(Setting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(Setting(key=key, value=value))
    db.commit()


@router.get("/settings/status")
def settings_status():
    """Check if sysadmin tab is enabled (SYSADMIN_PASSWORD set)."""
    return {"enabled": bool(get_settings().SYSADMIN_PASSWORD)}


class SettingsVerifyBody(BaseModel):
    password: str


@router.post("/settings/verify")
def settings_verify(body: SettingsVerifyBody):
    """Verify sysadmin password. Returns ok if valid."""
    settings = get_settings()
    if not settings.SYSADMIN_PASSWORD:
        raise HTTPException(status_code=404, detail="Sysadmin tab is not enabled")
    return {"ok": body.password == settings.SYSADMIN_PASSWORD}


@router.get("/settings")
def get_settings_api(
    db: Session = Depends(get_db),
    _: None = Depends(_verify_sysadmin_password),
):
    """Get settings (prompt, support_phone). Tokens shown masked."""
    settings = get_settings()
    system_prompt = _get_setting(db, "system_prompt")
    support_phone = _get_setting(db, "support_phone")
    return {
        "system_prompt": system_prompt or "",
        "support_phone": support_phone or settings.SUPPORT_PHONE,
        "tokens_masked": {
            "BOT_TOKEN": "***" if settings.BOT_TOKEN else "(не задан)",
            "YANDEXGPT_API_KEY": "***" if settings.YANDEXGPT_API_KEY else "(не задан)",
            "YANDEXGPT_FOLDER_ID": settings.YANDEXGPT_FOLDER_ID or "(не задан)",
        },
    }


class SettingsUpdateBody(BaseModel):
    system_prompt: Optional[str] = None
    support_phone: Optional[str] = None


@router.put("/settings")
def update_settings(
    body: SettingsUpdateBody,
    db: Session = Depends(get_db),
    _: None = Depends(_verify_sysadmin_password),
):
    """Update settings (prompt, support_phone)."""
    if body.system_prompt is not None:
        _set_setting(db, "system_prompt", body.system_prompt.strip() or None)
    if body.support_phone is not None:
        _set_setting(db, "support_phone", body.support_phone.strip() or None)
    return {"message": "Settings updated"}


class SearchResponse(BaseModel):
    chunks: List[dict]
    response: str


@router.get("/search", response_model=SearchResponse)
async def search_test(query: str, db: Session = Depends(get_db)):
    """Search and get LLM response for testing (used by Streamlit)."""
    chunks = search_similar(query, limit=5, score_threshold=0.5)
    system_prompt_row = db.query(Setting).filter(Setting.key == "system_prompt").first()
    system_prompt = system_prompt_row.value if system_prompt_row and system_prompt_row.value else None
    response = await generate_response(query, chunks, system_prompt=system_prompt)
    return SearchResponse(chunks=chunks, response=response)
