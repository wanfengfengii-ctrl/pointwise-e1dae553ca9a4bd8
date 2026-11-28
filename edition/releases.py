import json
from dataclasses import asdict, dataclass

from catalog.connections import index_connections
from catalog.revisions import read_catalog_revision
from edition.checks import CheckedRoute, check_route
from edition.proofs import build_entrance_proof, build_junction_proof
from edition.routes import parse_route_drafts
from edition.stops import ReleasedStop
from museum_core import Problem, encode, identifier, record_number, transaction


@dataclass(frozen=True)
class Release:
    release_id: int
    catalog_id: int
    area_id: str
    junction_id: str
    routes: tuple[CheckedRoute, ...]
    frames: dict[str, dict]


def freeze_release(connection, payload):
    catalog_id = record_number(payload.get('catalog_id'), 'catalog_id')
    junction_id = identifier(payload.get('junction_id'), 'junction_id')
    drafts = parse_route_drafts(payload.get('routes'))
    with transaction(connection):
        catalog = read_catalog_revision(connection, catalog_id)
        nodes = catalog.node_index()
        if junction_id not in nodes:
            raise Problem(422, 'unknown_junction', 'junction must belong to the catalog')
        connections = index_connections(catalog.connections)
        routes = tuple(check_route(draft, junction_id, nodes, connections) for draft in drafts)
        frames = {
            'entrance': build_entrance_proof(routes).payload(),
            'junction': build_junction_proof(routes, nodes).payload(),
        }
        body = encode({'junction_id': junction_id, 'routes': [asdict(route) for route in routes], 'frames': frames})
        cursor = connection.execute(
            'INSERT INTO releases(catalog_id, area_id, body) VALUES (?, ?, ?)',
            (catalog_id, catalog.area.area_id, body),
        )
        return Release(cursor.lastrowid, catalog_id, catalog.area.area_id, junction_id, routes, frames)


def read_release(connection, release_id):
    row = connection.execute(
        'SELECT catalog_id, area_id, body FROM releases WHERE release_id = ?', (release_id,)
    ).fetchone()
    if row is None:
        raise Problem(404, 'release_not_found', 'release does not exist')
    body = json.loads(row['body'])
    routes = []
    for route in body['routes']:
        stops = tuple(ReleasedStop(**stop) for stop in route['stops'])
        routes.append(CheckedRoute(**(route | {'stops': stops})))
    return Release(release_id, row['catalog_id'], row['area_id'], body['junction_id'], tuple(routes), body['frames'])


def find_released_route(release, route_id):
    return next((route for route in release.routes if route.route_id == route_id), None)
