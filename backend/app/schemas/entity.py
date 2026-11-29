"""Entity intelligence schemas."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class EntitySummaryOut(BaseModel):
    id: int
    entity_type: str
    normalized_value: str
    canonical_sample: str
    frequency: int
    is_common_indicator: bool
    first_observed: datetime
    last_observed: datetime
    report_count: int = 0
    channels: List[str] = []


class EntityReportOccurrence(BaseModel):
    report_id: int
    report_uid: str
    channel: str
    filename: str
    dataset_classification: str
    original_value: str
    start_offset: int
    end_offset: int
    extraction_method: str
    confidence: Optional[float] = None
    supporting_excerpt: str
    upload_timestamp: datetime
