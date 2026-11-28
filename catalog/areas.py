from dataclasses import dataclass

from museum_core import Problem, identifier, object_value


ROLES = ('entrance', 'junction')


@dataclass(frozen=True)
class Area:
    area_id: str
    entrance_device: str
    junction_device: str

    def device_for(self, role):
        return getattr(self, f'{role}_device')


def read_area(connection, area_id):
    rows = connection.execute(
        'SELECT role, device_id FROM area_devices WHERE area_id = ?', (area_id,)
    )
    devices = {row['role']: row['device_id'] for row in rows}
    if not devices:
        return None
    return Area(area_id, devices['entrance'], devices['junction'])


def require_device_role(area, device_id):
    if area is not None:
        for role in ROLES:
            if area.device_for(role) == device_id:
                return role
    raise Problem(409, 'device_scope', 'device is not registered for this area')


def register_area(connection, raw):
    raw = object_value(raw, 'area')
    area = Area(
        identifier(raw.get('area_id'), 'area_id'),
        identifier(raw.get('entrance_device'), 'entrance_device'),
        identifier(raw.get('junction_device'), 'junction_device'),
    )
    if area.entrance_device == area.junction_device:
        raise Problem(422, 'duplicate_device', 'entrance and junction need distinct devices')
    existing = read_area(connection, area.area_id)
    if existing == area:
        return existing
    if existing is not None:
        raise Problem(422, 'area_registration_conflict', 'area already has a device registration')
    owner = connection.execute(
        'SELECT device_id FROM area_devices WHERE device_id IN (?, ?)',
        (area.entrance_device, area.junction_device),
    ).fetchone()
    if owner is not None:
        raise Problem(422, 'duplicate_device', 'device already belongs to an area')
    connection.execute('INSERT INTO areas(area_id) VALUES (?)', (area.area_id,))
    connection.executemany(
        'INSERT INTO area_devices(device_id, area_id, role) VALUES (?, ?, ?)',
        [(area.device_for(role), area.area_id, role) for role in ROLES],
    )
    return area
