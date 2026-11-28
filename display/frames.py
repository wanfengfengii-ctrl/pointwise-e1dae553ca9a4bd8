import json
from dataclasses import dataclass

from museum_core import encode


@dataclass(frozen=True)
class DisplayedFrame:
    device_id: str
    area_id: str
    role: str
    release_id: int
    sequence: int
    frame: dict

    @classmethod
    def from_row(cls, row):
        return cls(
            row['device_id'], row['area_id'], row['role'], row['release_id'],
            row['sequence'], json.loads(row['frame']),
        )

    def storage_values(self):
        return self.device_id, self.area_id, self.role, self.release_id, self.sequence, encode(self.frame)


def match_approved_frame(approved, received):
    try:
        return encode(approved) == encode(received)
    except ValueError:
        return False


def next_display_sequence(connection, device_id):
    row = connection.execute(
        'SELECT sequence FROM current_frames WHERE device_id = ?', (device_id,)
    ).fetchone()
    return 1 if row is None else row['sequence'] + 1


def write_current_frame(connection, displayed, receipt_id):
    connection.execute(
        '''INSERT INTO current_frames(device_id, area_id, role, release_id, sequence, frame, receipt_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(device_id) DO UPDATE SET
               area_id = excluded.area_id, role = excluded.role, release_id = excluded.release_id,
               sequence = excluded.sequence, frame = excluded.frame, receipt_id = excluded.receipt_id''',
        (*displayed.storage_values(), receipt_id),
    )
