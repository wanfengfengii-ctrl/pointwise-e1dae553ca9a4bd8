from dataclasses import dataclass

from display.frames import DisplayedFrame, match_approved_frame
from display.receipts import DisplayReceipt, read_receipt
from museum_core import Problem


@dataclass(frozen=True)
class DisplayStatus:
    displayed: DisplayedFrame
    receipt: DisplayReceipt


def read_display_status(connection, device_id):
    """Read a current frame and its receipt in the caller's read view."""
    row = connection.execute(
        'SELECT * FROM current_frames WHERE device_id = ?', (device_id,)
    ).fetchone()
    if row is None:
        return None
    receipt = read_receipt(connection, row['receipt_id'])
    if receipt is None:
        raise Problem(409, 'display_evidence_conflict', 'current frame is missing its original receipt')
    return DisplayStatus(DisplayedFrame.from_row(row), receipt)


def require_current_receipt(connection, area, role, release, receipt_id):
    device = area.device_for(role)
    status = read_display_status(connection, device)
    if status is not None and status.receipt.receipt_id == receipt_id:
        frame = status.displayed
        approved = release.frames[role]
        if (
            frame.device_id == device and frame.area_id == area.area_id and frame.role == role
            and frame.release_id == release.release_id and frame == status.receipt.displayed
            and match_approved_frame(approved, frame.frame)
            and match_approved_frame(approved, status.receipt.displayed.frame)
        ):
            return status
    raise Problem(409, 'display_evidence_conflict', f'{role} receipt does not identify the current approved frame')
