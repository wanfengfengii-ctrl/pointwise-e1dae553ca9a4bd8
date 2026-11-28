from dataclasses import dataclass

from catalog.revisions import read_catalog_revision
from edition.releases import find_released_route, read_release
from edition.stops import find_released_stop
from museum_core import Problem
from visit.claims import read_claim


@dataclass(frozen=True)
class StopGuide:
    claim_id: str
    release_id: int
    route_id: str
    node_id: str
    title: str
    text: str
    next_node_id: str | None
    distance_metres: int


def get_stop_guide(connection, claim_id, node_id):
    claim = read_claim(connection, claim_id)
    if claim is None:
        raise Problem(404, 'claim_not_found', 'claim does not exist')
    release = read_release(connection, claim.release_id)
    route = find_released_route(release, claim.route_id)
    if route is None:
        raise Problem(409, 'claim_evidence_conflict', 'claim has no route in its frozen release')
    stop = find_released_stop(route.stops, route.stop_index, node_id)
    if stop is None:
        raise Problem(404, 'stop_not_found', 'node does not belong to the claimed route')
    catalog = read_catalog_revision(connection, release.catalog_id)
    node = catalog.node_index()[stop.node_id]
    return StopGuide(
        claim.claim_id, release.release_id, route.route_id, node.node_id,
        node.title, node.text, stop.next_node_id, stop.distance_metres,
    )
