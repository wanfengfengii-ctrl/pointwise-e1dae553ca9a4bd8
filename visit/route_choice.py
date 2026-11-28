from edition.releases import find_released_route, read_release
from museum_core import Problem, identifier, transaction
from visit.claims import insert_claim, read_claim
from visit.sessions import read_session


def choose_route(connection, round_id, payload):
    claim_id = identifier(payload.get('claim_id'), 'claim_id')
    route_id = identifier(payload.get('route_id'), 'route_id')
    with transaction(connection):
        prior = read_claim(connection, claim_id)
        if prior is not None:
            if (prior.round_id, prior.route_id) != (round_id, route_id):
                raise Problem(409, 'claim_conflict', 'claim number already has different parameters')
            return prior
        session = read_session(connection, round_id)
        if session.state != 'open':
            raise Problem(409, 'round_closed', 'opening round no longer accepts new claims')
        release = read_release(connection, session.release_id)
        route = find_released_route(release, route_id)
        if route is None:
            raise Problem(404, 'route_not_found', 'route is unavailable in this round')
        return insert_claim(connection, claim_id, session, route)
