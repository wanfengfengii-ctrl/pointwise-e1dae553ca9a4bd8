from dataclasses import dataclass

from museum_core import Problem, array_value, identifier, object_value, text_value


@dataclass(frozen=True)
class ExhibitNode:
    node_id: str
    title: str
    text: str


def parse_exhibit_nodes(raw):
    nodes = {}
    for item in array_value(raw, 'nodes'):
        item = object_value(item, 'node')
        node_id = identifier(item.get('node_id'), 'node_id')
        if node_id in nodes:
            raise Problem(422, 'duplicate_node', f'node {node_id} occurs twice')
        title = text_value(item.get('title'), 'title')
        if not title.strip():
            raise Problem(422, 'invalid_title', f'node {node_id} needs a title')
        nodes[node_id] = ExhibitNode(node_id, title, text_value(item.get('text'), 'text'))
    return tuple(nodes.values())
