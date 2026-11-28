from dataclasses import dataclass
from itertools import pairwise

from edition.routes import RouteDraft
from edition.stops import ReleasedStop, build_released_stops, index_released_stops
from museum_core import Problem


@dataclass(frozen=True)
class CheckedRoute:
    route_id: str
    label: str
    stops: tuple[ReleasedStop, ...]
    stop_index: dict[str, int]
    junction_next: str
    total_metres: int


def check_route(draft: RouteDraft, junction_id, node_ids, connections):
    for node in draft.nodes:
        if node not in node_ids:
            raise Problem(422, 'unknown_node', f'route {draft.route_id} contains unknown node {node}')
    leg_metres = []
    for source, target in pairwise(draft.nodes):
        metres = connections.get((source, target))
        if metres is None:
            raise Problem(422, 'missing_directed_edge', f'route {draft.route_id} cannot walk {source} to {target}')
        leg_metres.append(metres)
    stops = build_released_stops(draft.nodes, leg_metres)
    successors = {stop.next_node_id for stop in stops if stop.node_id == junction_id}
    if len(successors) != 1 or None in successors:
        raise Problem(422, 'ambiguous_junction', f'route {draft.route_id} needs one consistent junction successor')
    return CheckedRoute(
        draft.route_id,
        draft.label,
        stops,
        index_released_stops(stops),
        next(iter(successors)),
        stops[-1].distance_metres,
    )
