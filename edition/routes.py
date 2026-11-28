from dataclasses import dataclass

from museum_core import Problem, array_value, identifier, object_value, text_value


@dataclass(frozen=True)
class RouteDraft:
    route_id: str
    label: str
    nodes: tuple[str, ...]


def parse_route_drafts(raw):
    routes = []
    route_ids = set()
    for item in array_value(raw, 'routes'):
        item = object_value(item, 'route')
        route_id = identifier(item.get('route_id'), 'route_id')
        label = text_value(item.get('label'), 'label')
        nodes = tuple(identifier(node, 'route node') for node in array_value(item.get('nodes'), 'route nodes'))
        if route_id in route_ids:
            raise Problem(422, 'duplicate_route', f'route {route_id} occurs twice')
        if not nodes or not label.strip():
            raise Problem(422, 'empty_route', f'route {route_id} needs stops and a label')
        route_ids.add(route_id)
        routes.append(RouteDraft(route_id, label, nodes))
    if not routes:
        raise Problem(422, 'empty_release', 'the release needs at least one route')
    return tuple(routes)
