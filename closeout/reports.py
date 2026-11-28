from collections import Counter
from dataclasses import dataclass

from closeout.reconcile import SessionEvidence
from display.status import DisplayStatus


@dataclass(frozen=True)
class HandoverReport:
    round_id: int
    area_id: str
    release_id: int
    displays: dict[str, DisplayStatus]
    counts: dict[str, int]
    claim_ids: tuple[str, ...]


def build_handover_report(evidence: SessionEvidence):
    counts = Counter(claim.route_id for claim in evidence.claims)
    return HandoverReport(
        evidence.round_id, evidence.area_id, evidence.release_id, evidence.displays,
        {route_id: counts[route_id] for route_id in evidence.route_ids},
        tuple(claim.claim_id for claim in evidence.claims),
    )
