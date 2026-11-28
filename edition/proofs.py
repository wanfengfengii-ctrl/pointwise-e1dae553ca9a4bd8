from dataclasses import dataclass

from catalog.exhibits import ExhibitNode
from edition.checks import CheckedRoute


@dataclass(frozen=True)
class ApprovedFrame:
    role: str
    entries: tuple[dict[str, str | int], ...]

    def payload(self):
        return {'role': self.role, 'entries': [dict(entry) for entry in self.entries]}


def build_entrance_proof(routes: tuple[CheckedRoute, ...]):
    return ApprovedFrame('entrance', tuple(
        {'route_id': route.route_id, 'label': route.label, 'metres': route.total_metres}
        for route in routes
    ))


def build_junction_proof(routes: tuple[CheckedRoute, ...], nodes: dict[str, ExhibitNode]):
    return ApprovedFrame('junction', tuple(
        {
            'route_id': route.route_id,
            'label': route.label,
            'next_node_id': route.junction_next,
            'next_title': nodes[route.junction_next].title,
        }
        for route in routes
    ))
