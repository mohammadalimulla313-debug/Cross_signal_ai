"""Report upload, ingestion, and analysis schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DirectTextReportRequest(BaseModel):
    content: str = Field(..., min_length=3, max_length=200000)
    channel: str = Field(..., description="email | sms | call_transcript")
    filename: Optional[str] = Field(default="direct_submission.txt")
    dataset_classification: str = Field(default="synthetic", description="public | synthetic")
    scam_category: Optional[str] = Field(default="Uncategorized")
    ground_truth_label: Optional[str] = Field(default=None)
    report_timestamp: Optional[datetime] = Field(default=None)
    sender: Optional[str] = Field(default=None)
    subject: Optional[str] = Field(default=None)


class ExtractedEntityOut(BaseModel):
    id: int
    entity_id: int
    original_value: str
    normalized_value: str
    entity_type: str
    start_offset: int
    end_offset: int
    extraction_method: str
    confidence: Optional[float] = None
    supporting_excerpt: str = ""
    is_common_indicator: bool = False


class ReportSummaryOut(BaseModel):
    id: int
    report_uid: str
    filename: str
    channel: str
    source_type: str
    dataset_classification: str
    processing_status: str
    duplicate_of_report_id: Optional[int] = None
    scam_category: str
    ground_truth_label: Optional[str] = None
    classification_label: Optional[str] = None
    classification_probability: Optional[float] = None
    classifier_model_version: Optional[str] = None
    report_timestamp: Optional[datetime] = None
    upload_timestamp: datetime
    entity_count: int = 0
    excerpt: str = ""


class ReportDetailOut(ReportSummaryOut):
    original_content: str
    preprocessed_text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    classification_explanation: Dict[str, Any] = Field(default_factory=dict)
    entities: List[ExtractedEntityOut] = Field(default_factory=list)


class ClassificationPredictRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=100000)


class ClassificationPredictResponse(BaseModel):
    confidence: Optional[float] = None
    available: bool
    predicted_label: Optional[str] = None
    suspicious_probability: Optional[float] = None
    model_version: Optional[str] = None
    top_features: List[Dict[str, Any]] = Field(default_factory=list)
    explanation: str
