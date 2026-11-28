import json
from dataclasses import asdict, dataclass

from catalog.areas import Area, register_area
from catalog.connections import DirectedConnection, parse_connections
from catalog.exhibits import ExhibitNode, parse_exhibit_nodes
from museum_core import Problem, encode


@dataclass(frozen=True)
class CatalogRevision:
    catalog_id: int
    area: Area
    nodes: tuple[ExhibitNode, ...]
    connections: tuple[DirectedConnection, ...]

    def node_index(self):
        return {node.node_id: node for node in self.nodes}


def freeze_catalog(connection, payload):
    """Freeze a validated catalog within the caller's write transaction."""
    nodes = parse_exhibit_nodes(payload.get('nodes'))
    connections = parse_connections(payload.get('connections'), nodes)
    area = register_area(connection, payload.get('area'))
    body = encode({
        'area': asdict(area),
        'nodes': [asdict(node) for node in nodes],
        'connections': [asdict(edge) for edge in connections],
    })
    cursor = connection.execute(
        'INSERT INTO catalog_revisions(area_id, body) VALUES (?, ?)', (area.area_id, body)
    )
    return CatalogRevision(cursor.lastrowid, area, nodes, connections)


def read_catalog_revision(connection, catalog_id):
    row = connection.execute(
        'SELECT body FROM catalog_revisions WHERE catalog_id = ?', (catalog_id,)
    ).fetchone()
    if row is None:
        raise Problem(404, 'catalog_not_found', 'catalog revision does not exist')
    body = json.loads(row['body'])
    return CatalogRevision(
        catalog_id,
        Area(**body['area']),
        tuple(ExhibitNode(**node) for node in body['nodes']),
        tuple(DirectedConnection(**edge) for edge in body['connections']),
    )
