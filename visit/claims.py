import json
from dataclasses import asdict, dataclass

from museum_core import encode


@dataclass(frozen=True)
class RouteClaim:
    claim_id: str
    round_id: int
    release_id: int
    route_id: str
    summary: dict


def _claim(row):
    return RouteClaim(
        row['claim_id'], row['round_id'], row['release_id'], row['route_id'], json.loads(row['summary'])
    )


def read_claim(connection, claim_id):
    row = connection.execute('SELECT * FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()
    return None if row is None else _claim(row)


def insert_claim(connection, claim_id, session, route):
    summary = {
        'label': route.label,
        'total_metres': route.total_metres,
        'stops': [asdict(stop) for stop in route.stops],
    }
    claim = RouteClaim(claim_id, session.round_id, session.release_id, route.route_id, summary)
    connection.execute(
        'INSERT INTO claims(claim_id, round_id, release_id, route_id, summary) VALUES (?, ?, ?, ?, ?)',
        (claim.claim_id, claim.round_id, claim.release_id, claim.route_id, encode(summary)),
    )
    return claim


def list_session_claims(connection, round_id):
    rows = connection.execute('SELECT * FROM claims WHERE round_id = ? ORDER BY claim_id', (round_id,))
    return tuple(_claim(row) for row in rows)
