from dataclasses import dataclass

from catalog.exhibits import ExhibitNode
from museum_core import Problem, array_value, identifier, object_value


@dataclass(frozen=True)
class DirectedConnection:
    from_node: str
    to_node: str
    metres: int


def parse_connections(raw, nodes: tuple[ExhibitNode, ...]):
    node_ids = {node.node_id for node in nodes}
    seen = set()
    connections = []
    for item in array_value(raw, 'connections'):
        item = object_value(item, 'connection')
        source = identifier(item.get('from_node'), 'from_node')
        target = identifier(item.get('to_node'), 'to_node')
        metres = item.get('metres')
        if source not in node_ids or target not in node_ids:
            raise Problem(422, 'unknown_endpoint', f'connection {source} to {target} has an unknown endpoint')
        if type(metres) is not int or metres <= 0:
            raise Problem(422, 'invalid_metres', 'connection length must be a positive integer in metres')
        if (source, target) in seen:
            raise Problem(422, 'duplicate_connection', f'connection {source} to {target} occurs twice')
        seen.add((source, target))
        connections.append(DirectedConnection(source, target, metres))
    return tuple(connections)


def index_connections(connections):
    return {(edge.from_node, edge.to_node): edge.metres for edge in connections}
