import json
from dataclasses import asdict

from closeout.reports import HandoverReport
from museum_core import Problem, encode


def _report(row):
    if row is None:
        return None
    return {'report_id': row['report_id'], **json.loads(row['body'])}


def archive_handover(connection, report: HandoverReport):
    cursor = connection.execute(
        'INSERT INTO handovers(round_id, body) VALUES (?, ?)', (report.round_id, encode(asdict(report)))
    )
    return read_handover(connection, cursor.lastrowid)


def read_handover(connection, report_id):
    report = _report(connection.execute(
        'SELECT report_id, body FROM handovers WHERE report_id = ?', (report_id,)
    ).fetchone())
    if report is None:
        raise Problem(404, 'report_not_found', 'handover report does not exist')
    return report


def find_session_handover(connection, round_id):
    return _report(connection.execute(
        'SELECT report_id, body FROM handovers WHERE round_id = ?', (round_id,)
    ).fetchone())
