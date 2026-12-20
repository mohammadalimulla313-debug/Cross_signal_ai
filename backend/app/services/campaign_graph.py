"""Build inferred groups without writing any new direct links."""
from collections import defaultdict
import json
import networkx as nx
from sqlalchemy.orm import selectinload

from ..models import Entity, Report, ReportEntity, Relationship


def campaign_graph(db, min_score):
    rows = (db.query(Relationship).options(selectinload(Relationship.evidence_items))
            .filter(Relationship.overall_score >= min_score,
                    Relationship.status.in_(("confirmed", "candidate"))).all())
    graph = nx.Graph()
    weak = nx.Graph()
    hosts = defaultdict(nx.Graph)
    for rel in rows:
        reliable = rel.status == "confirmed"
        host_keys = set()
        for item in rel.evidence_items:
            if item.evidence_type != "shared_entity":
                continue
            info = json.loads(item.details_json or "{}")
            kind = (item.indicator_value or "").partition(":")[0]
            # Older evidence recorded common/frequent flags before the independent flag.
            legacy = info.get("is_common_indicator") is False and not info.get("frequent")
            if (info.get("independent", legacy) and info.get("host_assessment") == "shared host"
                    and info.get("dedup_key") and info.get("document_frequency", 0) >= 3):
                host_keys.add(info["dedup_key"])
            if info.get("independent", legacy) and (
                kind in {"phone","email","upi","campaign_reference"} or
                info.get("host_assessment") == "shared resource"
            ):
                reliable = True
        target = graph if reliable else weak
        target.add_edge(rel.report_a_id, rel.report_b_id, relationship=rel)
        for host in host_keys:
            hosts[host].add_edge(rel.report_a_id, rel.report_b_id, relationship=rel)
    # Recover closed groups on dedicated infrastructure. An ambiguous pivot
    # touching another group cannot join the two through a single host.
    closed = []
    for network in hosts.values():
        for nodes in nx.connected_components(network):
            sub = network.subgraph(nodes)
            if len(nodes) >= 3 and 2*sub.size() == len(nodes)*(len(nodes)-1):
                closed.append(sub)
    support = defaultdict(int)
    for sub in closed:
        for node in sub:
            support[node] += 1
    for sub in closed:
        if all(node not in graph and support[node] == 1 for node in sub):
            graph.add_edges_from(sub.edges(data=True))
    # Standalone suggestions can be shown, but weak edges cannot extend a group.
    for a, b, data in weak.edges(data=True):
        if a not in graph and b not in graph and weak.degree(a) == weak.degree(b) == 1:
            graph.add_edge(a, b, **data)
    return graph


def group_inputs(db, graph):
    ids = list(graph)
    reports = {r.id:r for r in db.query(Report).filter(Report.id.in_(ids))}
    links = defaultdict(list)
    for link, entity in (db.query(ReportEntity, Entity).join(Entity, ReportEntity.entity_id == Entity.id)
                         .filter(ReportEntity.report_id.in_(ids))):
        links[link.report_id].append((link, entity))
    for component in sorted(nx.connected_components(graph), key=len, reverse=True):
        keys = sorted(component)
        yield ([reports[r] for r in keys], [pair for r in keys for pair in links[r]],
               [data["relationship"] for _, _, data in graph.subgraph(keys).edges(data=True)])
