"""Investigation case management and threat intelligence schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(default="")
    lead_analyst: str = Field(default="Lead Investigator")
    report_ids: List[int] = Field(default_factory=list)
    cluster_ids: List[int] = Field(default_factory=list)


class CaseUpdateStatusRequest(BaseModel):
    status: str


class CaseAddReportsRequest(BaseModel):
    report_ids: List[int] = Field(..., min_length=1)


class CaseAddNoteRequest(BaseModel):
    author: str = Field(default="Lead Investigator")
    note: str = Field(..., min_length=2, max_length=4000)


class CaseOut(BaseModel):
    id: int
    case_uid: str
    title: str
    description: str
    status: str
    lead_analyst: str
    report_ids: List[int]
    linked_cluster_ids: List[int]
    notes: List[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class ThreatIntelLookupRequest(BaseModel):
    indicator: str = Field(..., min_length=3, max_length=512)
    indicator_type: str = Field(default="url", description="url | domain")
