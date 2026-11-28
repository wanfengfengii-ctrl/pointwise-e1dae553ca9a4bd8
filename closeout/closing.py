from closeout.archive import archive_handover, find_session_handover
from closeout.reconcile import collect_session_evidence
from closeout.reports import build_handover_report
from museum_core import Problem, transaction
from visit.sessions import mark_session_closed, read_session


def close_session(connection, round_id):
    with transaction(connection):
        session = read_session(connection, round_id)
        prior = find_session_handover(connection, round_id)
        if prior is not None:
            return prior
        if session.state != 'open':
            raise Problem(409, 'round_evidence_conflict', 'closed round has no archived report')
        evidence = collect_session_evidence(connection, session)
        report = archive_handover(connection, build_handover_report(evidence))
        mark_session_closed(connection, round_id)
        return report
