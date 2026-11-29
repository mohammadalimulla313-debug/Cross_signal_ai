"""PDF, CSV exports (with custom section builder & formula injection safety), and SQLite database backups."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.permissions import get_current_user, require_roles
from ...database import get_db
from ...models import User
from ...services.report_generator import (
    create_database_backup,
    export_audit_csv,
    export_cases_csv,
    export_clusters_csv,
    export_entities_csv,
    export_relationships_csv,
    export_reports_csv,
    export_timeline_csv,
    generate_case_pdf,
    list_database_backups,
)

router = APIRouter(tags=["exports-and-backups"])


class PdfExportRequest(BaseModel):
    case_id: int
    sections: Optional[List[str]] = None


class CsvExportRequest(BaseModel):
    target: str = Field(..., pattern="^(reports|entities|relationships|clusters|timeline|cases|audit)$")


@router.get("/exports/case/{case_id}/pdf")
def download_case_pdf(
    case_id: int,
    sections: Optional[str] = Query(default=None, description="Comma-separated sections to include"),
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    sec_list = [s.strip() for s in sections.split(",") if s.strip()] if sections else None
    pdf_path = generate_case_pdf(db, case_id, actor=user.email, sections=sec_list)
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=pdf_path.name,
    )


@router.post("/exports/pdf")
def post_case_pdf(
    payload: PdfExportRequest,
    user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    pdf_path = generate_case_pdf(db, payload.case_id, actor=user.email, sections=payload.sections)
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=pdf_path.name,
    )


@router.get("/exports/reports/csv")
def download_reports_csv(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_reports_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_reports.csv"'},
    )


@router.get("/exports/entities/csv")
def download_entities_csv(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_entities_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_entities.csv"'},
    )


@router.get("/exports/relationships/csv")
def download_relationships_csv(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_relationships_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_relationships.csv"'},
    )


@router.get("/exports/clusters/csv")
def download_clusters_csv(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_clusters_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_clusters.csv"'},
    )


@router.get("/exports/timeline/csv")
def download_timeline_csv(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_timeline_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_timeline.csv"'},
    )


@router.get("/exports/cases/csv")
def download_cases_csv(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_cases_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_cases.csv"'},
    )


@router.get("/exports/audit/csv")
def download_audit_csv(
    _user: User = Depends(require_roles("administrator", "investigator")),
    db: Session = Depends(get_db),
):
    return Response(
        content=export_audit_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crosssignal_audit.csv"'},
    )


@router.post("/exports/csv")
def post_csv_export(
    payload: CsvExportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.target == "audit" and user.role not in ("administrator", "investigator"):
        raise HTTPException(status_code=403, detail="Audit export requires administrator or investigator role")
    exporters = {
        "reports": export_reports_csv,
        "entities": export_entities_csv,
        "relationships": export_relationships_csv,
        "clusters": export_clusters_csv,
        "timeline": export_timeline_csv,
        "cases": export_cases_csv,
        "audit": export_audit_csv,
    }
    return Response(
        content=exporters[payload.target](db),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="crosssignal_{payload.target}.csv"'},
    )


@router.post("/system/backup")
def trigger_backup(
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    return create_database_backup(db, actor=admin.email)


@router.get("/system/backups")
def get_backups(
    _user: User = Depends(require_roles("administrator", "investigator")),
):
    return {"items": list_database_backups()}
