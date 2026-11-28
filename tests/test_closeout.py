from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from museum_core import connect_database, transaction
from tests.support import MuseumCase, MuseumHarness, WriteGate, device_path, emit_scenario


class CloseoutTests(MuseumCase):
    def test_report_reopen(self):
        release, receipts, round_id = self.prepared()
        self.choose(round_id, 'a1')
        second = self.choose(round_id, 'a2')
        self.assertEqual(self.choose(round_id, 'a2'), second)
        self.choose(round_id, 'b1', 'B')
        real_displays = {
            'entrance': self.api('GET', device_path('door', 'current')),
            'junction': self.api('GET', device_path('fork', 'current')),
        }
        handover = self.close_round(round_id)
        expected = {'A': 2, 'B': 1}
        self.assertEqual(handover['counts'], expected)
        self.assertEqual(handover['claim_ids'], ['a1', 'a2', 'b1'])
        self.assertEqual(handover['displays'], real_displays)
        self.assertEqual(handover['round_id'], round_id)
        self.assertEqual(handover['release_id'], release['release_id'])
        self.museum.reopen()
        retrieved = self.api('GET', f"/reports/{handover['report_id']}")
        self.assertEqual(retrieved, handover)
        self.assertEqual(self.api('GET', '/claims/a2/stops/X')['distance_metres'], 11)
        downstream = {
            'counts': retrieved['counts'],
            'receipts': {role: item['receipt']['receipt_id'] for role, item in retrieved['displays'].items()},
            'state': self.api('GET', f'/rounds/{round_id}')['state'],
        }
        downstream_expected = {'counts': expected, 'receipts': receipts, 'state': 'closed'}
        self.assertEqual(downstream, downstream_expected)
        emit_scenario(
            'v7', inputs={'round_id': round_id, 'claims': [['a1', 'A'], ['a2', 'A'], ['a2', 'A'], ['b1', 'B']]},
            expected=expected, actual=handover['counts'], downstream_expected=downstream_expected, downstream_actual=downstream,
            code_paths=['visit/claims.py', 'closeout/reconcile.py', 'closeout/reports.py', 'closeout/archive.py'],
            oracle='The distinct original numbers are a1, a2 and b1. The opening receipts were read from both devices before closing.',
        )

    def test_same_release_later_round(self):
        release, receipts, first = self.prepared()
        self.choose(first, 'first-a1')
        self.choose(first, 'first-a2')
        report_one = self.close_round(first)
        later = self.open(release, receipts)['round_id']
        self.assertNotEqual(first, later)
        self.choose(later, 'later-a')
        self.choose(later, 'later-b', 'B')
        report_two = self.close_round(later)
        self.museum.reopen()
        self.assertEqual(self.api('GET', f"/reports/{report_one['report_id']}")['counts'], {'A': 2, 'B': 0})
        self.assertEqual(self.api('GET', f"/reports/{report_two['report_id']}")['counts'], {'A': 1, 'B': 1})
        self.assertEqual(report_two['claim_ids'], ['later-a', 'later-b'])
        self.assertEqual(report_two['displays'], report_one['displays'])

    def test_report_replay(self):
        release, receipts, round_id = self.prepared()
        self.choose(round_id, 'original')
        original = self.close_round(round_id)
        future = self.release(only='B')
        self.load(future, prefix='future')
        self.museum.reopen()
        self.assertEqual(self.close_round(round_id), original)
        self.assertEqual(self.api('GET', f'/rounds/{round_id}/report'), original)
        self.assertEqual(original['displays']['entrance']['receipt']['receipt_id'], receipts['entrance'])
        self.assertEqual(original['release_id'], release['release_id'])
        self.assertEqual(self.api('GET', device_path('door', 'current'))['displayed']['release_id'], future['release_id'])

    def test_report_unknown(self):
        _, _, round_id = self.prepared()
        self.assertEqual(self.api('GET', '/reports/999', status=404)['error'], 'report_not_found')
        self.api('GET', f'/rounds/{round_id}/report', status=404)
        self.assertEqual(self.api('GET', f'/rounds/{round_id}')['state'], 'open')

    def test_no_new_claim_after_close(self):
        _, _, round_id = self.prepared()
        claim = self.choose(round_id, 'known')
        handover = self.close_round(round_id)
        self.assertEqual(self.choose(round_id, 'late', status=409)['error'], 'round_closed')
        self.api('GET', '/claims/late', status=404)
        self.assertEqual(self.choose(round_id, 'known'), claim)
        self.assertEqual(self.api('GET', '/claims/known/stops/J')['next_node_id'], 'X')
        self.assertEqual(self.api('GET', f"/reports/{handover['report_id']}"), handover)

    def test_evidence_conflict(self):
        _, receipts, round_id = self.prepared()
        with closing(connect_database(self.museum.database)) as connection, transaction(connection):
            connection.execute('UPDATE sessions SET junction_receipt_id = ? WHERE round_id = ?', (receipts['entrance'], round_id))
        self.assertEqual(self.close_round(round_id, status=409)['error'], 'display_evidence_conflict')
        self.api('GET', f'/rounds/{round_id}/report', status=404)
        self.assertEqual(self.api('GET', '/areas/hall/open')['round_id'], round_id)
        self.choose(round_id, 'still-open')
        with closing(connect_database(self.museum.database)) as connection, transaction(connection):
            connection.execute('UPDATE sessions SET junction_receipt_id = ? WHERE round_id = ?', (receipts['junction'], round_id))
        self.assertEqual(self.close_round(round_id)['counts'], {'A': 1, 'B': 0})

    def test_unknown_round(self):
        self.assertEqual(self.close_round(999, status=404)['error'], 'round_not_found')
        self.api('GET', '/rounds/999/report', status=404)

    def test_claim_close_race(self):
        release, receipts, first = self.prepared()
        gate = WriteGate()
        with MuseumHarness(self.museum.database, sample=False, connection_factory=gate.connect) as gated:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(gated.request, 'POST', f'/rounds/{first}/choose', {
                    'claim_id': 'after-close', 'route_id': 'A',
                })
                try:
                    self.assertTrue(gate.arrived.wait(5), 'claim did not reach the transaction boundary')
                    first_report = self.close_round(first)
                finally:
                    gate.resume.set()
                status, error = pending.result(timeout=10)
                self.assertEqual((status, error['error']), (409, 'round_closed'))
        self.api('GET', '/claims/after-close', status=404)
        self.assertEqual(first_report['counts'], {'A': 0, 'B': 0})
        self.assertEqual(self.api('GET', f'/rounds/{first}/report'), first_report)

        later = self.open(release, receipts)['round_id']
        gate = WriteGate()
        with MuseumHarness(self.museum.database, sample=False, connection_factory=gate.connect) as gated:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(gated.request, 'POST', f'/rounds/{later}/close', {})
                try:
                    self.assertTrue(gate.arrived.wait(5), 'close did not reach the transaction boundary')
                    self.choose(later, 'before-close', 'B')
                finally:
                    gate.resume.set()
                status, later_report = pending.result(timeout=10)
                self.assertEqual(status, 200)
        self.assertEqual(later_report['counts'], {'A': 0, 'B': 1})
        self.assertEqual(later_report['claim_ids'], ['before-close'])
        self.assertEqual(self.api('GET', '/claims/before-close')['round_id'], later)
        self.assertEqual(self.api('GET', f'/rounds/{later}/report'), later_report)
