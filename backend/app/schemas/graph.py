"""Evidence graph and incident cluster schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class GraphNodeOut(BaseModel):
    id: str
    label: str
    node_type: str  # report | url | domain | phone | email | organisation
    status: str = ""
    channel: str = ""
    degree: int = 0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    edge_type: str  # contains_entity | shares_entity | candidate_relationship | confirmed_relationship | rejected_relationship
    label: str = ""
    weight: float = 1.0
    relationship_id: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EvidenceGraphOut(BaseModel):
    nodes: List[GraphNodeOut]
    edges: List[GraphEdgeOut]
    stats: Dict[str, Any]


class ClusterCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    report_ids: List[int] = Field(default_factory=list)
    summary: str = Field(default="")


class ClusterUpdateRequest(BaseModel):
    name: Optional[str] = None
    analyst_status: Optional[str] = None  # candidate | confirmed | rejected | needs_review
    cluster_type: Optional[str] = None  # machine_suggested | analyst_confirmed
    add_report_ids: List[int] = Field(default_factory=list)
    remove_report_ids: List[int] = Field(default_factory=list)
    merge_cluster_id: Optional[int] = None
    summary: Optional[str] = None


class ClusterOut(BaseModel):
    id: int
    cluster_uid: str
    name: str
    cluster_type: str
    analyst_status: str
    channel_diversity: int
    report_ids: List[int]
    shared_entities: List[Dict[str, Any]]
    summary: str
    created_at: datetime
    updated_at: datetime
