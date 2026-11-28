from dataclasses import dataclass

from catalog.areas import ROLES, read_area
from display.status import DisplayStatus, require_current_receipt
from edition.releases import read_release
from museum_core import Problem
from visit.claims import RouteClaim, list_session_claims


@dataclass(frozen=True)
class SessionEvidence:
    round_id: int
    area_id: str
    release_id: int
    route_ids: tuple[str, ...]
    displays: dict[str, DisplayStatus]
    claims: tuple[RouteClaim, ...]


def collect_session_evidence(connection, session):
    area = read_area(connection, session.area_id)
    release = read_release(connection, session.release_id)
    if area is None or area.area_id != release.area_id:
        raise Problem(409, 'round_evidence_conflict', 'round and release do not belong to the same area')
    displays = {
        role: require_current_receipt(connection, area, role, release, session.receipt_ids[role])
        for role in ROLES
    }
    route_ids = tuple(route.route_id for route in release.routes)
    known_routes = set(route_ids)
    claims = list_session_claims(connection, session.round_id)
    for claim in claims:
        if claim.round_id != session.round_id or claim.release_id != session.release_id or claim.route_id not in known_routes:
            raise Problem(409, 'claim_evidence_conflict', 'claim does not belong to the closing round and release')
    return SessionEvidence(session.round_id, area.area_id, release.release_id, route_ids, displays, claims)
