from dataclasses import asdict

from catalog.areas import ROLES, read_area
from display.status import require_current_receipt
from edition.releases import read_release
from museum_core import Problem, record_number, transaction
from visit.sessions import find_open_session, insert_open_session


def open_area(connection, area_id, payload):
    release_id = record_number(payload.get('release_id'), 'release_id')
    supplied = payload.get('receipts')
    if not isinstance(supplied, dict) or set(supplied) != set(ROLES) or any(supplied[role] is None for role in ROLES):
        raise Problem(409, 'missing_receipts', 'opening requires both device receipts by role')
    receipts = {role: record_number(supplied[role], f'{role} receipt') for role in ROLES}
    with transaction(connection):
        area = read_area(connection, area_id)
        if area is None:
            raise Problem(404, 'area_not_found', 'area does not exist')
        if find_open_session(connection, area_id) is not None:
            raise Problem(409, 'area_open', 'area already has an open round')
        release = read_release(connection, release_id)
        if release.area_id != area_id:
            raise Problem(409, 'release_scope', 'release belongs to a different area')
        for role in ROLES:
            require_current_receipt(connection, area, role, release, receipts[role])
        session = insert_open_session(connection, area_id, release_id, receipts)
        return asdict(session) | {'route_ids': [route.route_id for route in release.routes]}
