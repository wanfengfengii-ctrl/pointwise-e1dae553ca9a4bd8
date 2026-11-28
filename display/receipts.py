from dataclasses import dataclass

from display.frames import DisplayedFrame


@dataclass(frozen=True)
class DisplayReceipt:
    receipt_id: int
    order_id: str
    displayed: DisplayedFrame


def _receipt(row):
    if row is None:
        return None
    return DisplayReceipt(row['receipt_id'], row['order_id'], DisplayedFrame.from_row(row))


def record_receipt(connection, order_id, displayed):
    cursor = connection.execute(
        '''INSERT INTO display_receipts(device_id, area_id, role, release_id, sequence, frame, order_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (*displayed.storage_values(), order_id),
    )
    return DisplayReceipt(cursor.lastrowid, order_id, displayed)


def read_receipt(connection, receipt_id):
    return _receipt(connection.execute(
        'SELECT * FROM display_receipts WHERE receipt_id = ?', (receipt_id,)
    ).fetchone())


def find_order_receipt(connection, device_id, order_id):
    return _receipt(connection.execute(
        'SELECT * FROM display_receipts WHERE device_id = ? AND order_id = ?', (device_id, order_id)
    ).fetchone())
