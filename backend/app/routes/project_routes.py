from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_workspace_access
from ..config import get_settings
from ..db import get_db
from ..models import Document, ExtractedDataPoint, PricingRun, Project, TextNote, User
from ..schemas import (
    DataPointOut,
    DataPointUpdate,
    ProjectCreate,
    ProjectOut,
    RunCreate,
    RunOut,
    TextNoteIn,
)
from ..services.ingestion import ingest_document, ingest_note, project_upload_dir
from ..services.objectives import OBJECTIVE_IDS, OBJECTIVES
from ..services.orchestrator import run_pricing_for_project

router = APIRouter(prefix="/api", tags=["projects"])


@router.get("/objectives")
def list_objectives():
    return OBJECTIVES


# ----- projects -----
@router.get("/workspaces/{workspace_id}/projects", response_model=list[ProjectOut])
def list_projects(workspace_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_workspace_access(workspace_id, db, user)
    return (
        db.query(Project)
        .filter_by(workspace_id=workspace_id)
        .order_by(Project.created_at.desc())
        .all()
    )


@router.post("/workspaces/{workspace_id}/projects", response_model=ProjectOut)
def create_project(
    workspace_id: int,
    body: ProjectCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_workspace_access(workspace_id, db, user)
    if body.pricing_objective and body.pricing_objective not in OBJECTIVE_IDS:
        raise HTTPException(status_code=400, detail="Unknown pricing_objective")
    p = Project(
        workspace_id=workspace_id,
        name=body.name,
        pricing_objective=body.pricing_objective,
        created_by_user_id=user.id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _load_project(project_id: int, db: Session, user: User) -> Project:
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    require_workspace_access(p.workspace_id, db, user)
    return p


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _load_project(project_id, db, user)


# ----- uploads -----
@router.post("/projects/{project_id}/upload")
async def upload_document(
    project_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _load_project(project_id, db, user)
    settings = get_settings()
    pdir = project_upload_dir(settings.upload_dir, project.id)
    suffix = Path(file.filename or "file").suffix or ""
    safe_name = f"{uuid.uuid4().hex}{suffix}"
    dest = pdir / safe_name
    with dest.open("wb") as fh:
        shutil.copyfileobj(file.file, fh)
    size = dest.stat().st_size
    doc = Document(
        project_id=project.id,
        filename=file.filename or safe_name,
        mime_type=file.content_type or "",
        size_bytes=size,
        storage_path=str(dest),
        uploaded_by_user_id=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    n = ingest_document(db, project, doc)
    return {"document_id": doc.id, "filename": doc.filename, "chunks": n, "status": doc.parse_status}


@router.get("/projects/{project_id}/documents")
def list_documents(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = _load_project(project_id, db, user)
    return [
        {
            "id": d.id, "filename": d.filename, "mime_type": d.mime_type,
            "size_bytes": d.size_bytes, "parse_status": d.parse_status,
            "uploaded_at": d.uploaded_at.isoformat(),
        }
        for d in db.query(Document).filter_by(project_id=project.id).order_by(Document.uploaded_at.desc()).all()
    ]


# ----- notes -----
@router.post("/projects/{project_id}/notes")
def add_note(
    project_id: int,
    body: TextNoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _load_project(project_id, db, user)
    note = TextNote(project_id=project.id, content=body.content, created_by_user_id=user.id)
    db.add(note)
    db.commit()
    db.refresh(note)
    ingest_note(db, project, note)
    return {"note_id": note.id}


@router.get("/projects/{project_id}/notes")
def list_notes(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = _load_project(project_id, db, user)
    return [
        {"id": n.id, "content": n.content, "created_at": n.created_at.isoformat()}
        for n in db.query(TextNote).filter_by(project_id=project.id).order_by(TextNote.created_at.desc()).all()
    ]


# ----- extracted data -----
@router.get("/projects/{project_id}/data_points", response_model=list[DataPointOut])
def list_data_points(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = _load_project(project_id, db, user)
    return (
        db.query(ExtractedDataPoint)
        .filter_by(project_id=project.id)
        .order_by(ExtractedDataPoint.category, ExtractedDataPoint.key)
        .all()
    )


@router.patch("/data_points/{dp_id}", response_model=DataPointOut)
def update_data_point(
    dp_id: int,
    body: DataPointUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    dp = db.get(ExtractedDataPoint, dp_id)
    if not dp:
        raise HTTPException(status_code=404, detail="Not found")
    _load_project(dp.project_id, db, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(dp, k, v)
    # Manual edit implies confidence boost + no longer flagged
    dp.confidence = max(dp.confidence, 0.9)
    dp.needs_review = False
    dp.source_type = "form"
    db.commit()
    db.refresh(dp)
    return dp


# ----- runs -----
@router.post("/projects/{project_id}/runs", response_model=RunOut)
def create_run(
    project_id: int,
    body: RunCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _load_project(project_id, db, user)
    if body.pricing_objective not in OBJECTIVE_IDS:
        raise HTTPException(status_code=400, detail="Unknown pricing_objective")
    project.pricing_objective = body.pricing_objective
    db.commit()
    run = run_pricing_for_project(db, project, body.pricing_objective, user.id)
    return run


@router.get("/projects/{project_id}/runs", response_model=list[RunOut])
def list_runs(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = _load_project(project_id, db, user)
    return (
        db.query(PricingRun)
        .filter_by(project_id=project.id)
        .order_by(PricingRun.version_number.desc())
        .all()
    )


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = db.get(PricingRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    _load_project(run.project_id, db, user)
    return run


@router.get("/runs/{run_id}/download")
def download_run_excel(run_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = db.get(PricingRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    _load_project(run.project_id, db, user)
    if not run.excel_path or not Path(run.excel_path).exists():
        raise HTTPException(status_code=404, detail="Excel not available")
    return FileResponse(
        run.excel_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=Path(run.excel_path).name,
    )
