from dataclasses import dataclass

from catalog.areas import read_area, require_device_role
from display.frames import DisplayedFrame, match_approved_frame, next_display_sequence, write_current_frame
from display.receipts import find_order_receipt, record_receipt
from edition.releases import read_release
from museum_core import Problem, identifier, object_value, record_number, transaction
from visit.sessions import find_open_session


@dataclass(frozen=True)
class ShowOrder:
    area_id: str
    device_id: str
    order_id: str
    release_id: int
    frame: dict

    @classmethod
    def from_payload(cls, area_id, device_id, payload):
        return cls(
            area_id, device_id,
            identifier(payload.get('order_id'), 'order_id'),
            record_number(payload.get('release_id'), 'release_id'),
            object_value(payload.get('frame'), 'frame'),
        )


def submit_show_order(connection, order):
    with transaction(connection):
        area = read_area(connection, order.area_id)
        role = require_device_role(area, order.device_id)
        prior = find_order_receipt(connection, order.device_id, order.order_id)
        if prior is not None:
            displayed = prior.displayed
            if displayed.release_id != order.release_id or not match_approved_frame(displayed.frame, order.frame):
                raise Problem(409, 'order_conflict', 'order number already has different parameters')
            return prior
        if find_open_session(connection, area.area_id) is not None:
            raise Problem(409, 'area_open', 'ordinary first-time loads require a closed area')
        release = read_release(connection, order.release_id)
        if release.area_id != area.area_id:
            raise Problem(409, 'release_scope', 'release belongs to a different area')
        approved = release.frames[role]
        if not match_approved_frame(approved, order.frame):
            raise Problem(409, 'unapproved_frame', 'frame does not match the device proof')
        displayed = DisplayedFrame(
            order.device_id, area.area_id, role, order.release_id,
            next_display_sequence(connection, order.device_id), approved,
        )
        receipt = record_receipt(connection, order.order_id, displayed)
        write_current_frame(connection, displayed, receipt.receipt_id)
        return receipt
