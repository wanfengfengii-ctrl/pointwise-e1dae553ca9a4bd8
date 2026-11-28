from dataclasses import dataclass

from museum_core import Problem


@dataclass(frozen=True)
class OpenSession:
    round_id: int
    area_id: str
    release_id: int
    receipt_ids: dict[str, int]
    state: str


def _session(row):
    return OpenSession(
        row['round_id'], row['area_id'], row['release_id'],
        {'entrance': row['entrance_receipt_id'], 'junction': row['junction_receipt_id']},
        row['state'],
    )


def find_open_session(connection, area_id):
    row = connection.execute(
        "SELECT * FROM sessions WHERE area_id = ? AND state = 'open'", (area_id,)
    ).fetchone()
    return None if row is None else _session(row)


def read_session(connection, round_id):
    row = connection.execute('SELECT * FROM sessions WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        raise Problem(404, 'round_not_found', 'opening round does not exist')
    return _session(row)


def insert_open_session(connection, area_id, release_id, receipts):
    cursor = connection.execute(
        '''INSERT INTO sessions(area_id, release_id, entrance_receipt_id, junction_receipt_id, state)
           VALUES (?, ?, ?, ?, 'open')''',
        (area_id, release_id, receipts['entrance'], receipts['junction']),
    )
    return OpenSession(cursor.lastrowid, area_id, release_id, dict(receipts), 'open')


def mark_session_closed(connection, round_id):
    cursor = connection.execute(
        "UPDATE sessions SET state = 'closed' WHERE round_id = ? AND state = 'open'", (round_id,)
    )
    if cursor.rowcount != 1:
        raise Problem(409, 'round_closed', 'opening round is already closed')
