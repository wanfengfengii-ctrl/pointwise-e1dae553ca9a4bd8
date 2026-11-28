from copy import deepcopy

from tests.support import (
    MuseumCase, MuseumHarness, ReadbackUnavailable, ReplyUnavailable, device_path, emit_scenario,
)


class PreparationTests(MuseumCase):
    def test_open_with_confirmed_frames(self):
        inputs = self.route_payload()
        release = self.api('POST', '/releases', inputs)
        route = release['routes'][0]
        actual = {
            'prefix': [stop['distance_metres'] for stop in route['stops']],
            'total': route['total_metres'],
            'fork': {row['route_id']: row['next_node_id'] for row in release['frames']['junction']['entries']},
        }
        expected = {'prefix': [0, 4, 11], 'total': 11, 'fork': {'A': 'X', 'B': 'Y'}}
        self.assertEqual(actual, expected)
        self.assertEqual(self.api('GET', f"/releases/{release['release_id']}"), release)
        receipts = self.load(release)
        for role, device in [('entrance', 'door'), ('junction', 'fork')]:
            current = self.api('GET', device_path(device, 'current'))
            original = self.api('GET', f'/receipts/{receipts[role]}')
            self.assertEqual(current['receipt'], original)
            self.assertEqual(current['displayed'], original['displayed'])
            self.assertEqual(current['displayed']['frame'], release['frames'][role])
            self.assertEqual(current['displayed']['sequence'], 1)
        opened = self.open(release, receipts)
        self.assertEqual(opened['receipt_ids'], receipts)
        current = self.api('GET', device_path('door', 'current'))
        downstream = {
            'state': opened['state'], 'route_ids': opened['route_ids'],
            'entrance_metres': current['displayed']['frame']['entries'][0]['metres'],
        }
        expected_downstream = {'state': 'open', 'route_ids': ['A', 'B'], 'entrance_metres': 11}
        self.assertEqual(downstream, expected_downstream)
        emit_scenario(
            'v1', inputs=inputs | {'legs_metres': [4, 7, 9]}, expected=expected, actual=actual,
            downstream_expected=expected_downstream, downstream_actual=downstream,
            code_paths=['edition/checks.py', 'edition/stops.py', 'edition/proofs.py', 'display/orders.py', 'visit/opening.py'],
            oracle='4 + 7 gives 11 metres, and the entries after J in the submitted walks are X and Y.',
        )

    def test_catalog_rejection(self):
        original = self.catalog_payload()
        variants = []
        for invalid in [0, -1, True, 1.5, '4']:
            payload = deepcopy(original)
            payload['connections'][0]['metres'] = invalid
            variants.append((f'metres {invalid!r}', payload, 'invalid_metres'))
        payload = deepcopy(original)
        payload['connections'][0]['to_node'] = 'unknown'
        variants.append(('unknown endpoint', payload, 'unknown_endpoint'))
        payload = deepcopy(original)
        payload['nodes'].append(payload['nodes'][0])
        variants.append(('duplicate node', payload, 'duplicate_node'))
        payload = deepcopy(original)
        payload['connections'].append(payload['connections'][0])
        variants.append(('duplicate edge', payload, 'duplicate_connection'))
        payload = deepcopy(original)
        payload['area'] = {'area_id': 'annex', 'entrance_device': 'door', 'junction_device': 'annex-fork'}
        variants.append(('device reused across areas', payload, 'duplicate_device'))
        payload = deepcopy(original)
        payload['area']['junction_device'] = 'door'
        variants.append(('device reused in both roles', payload, 'duplicate_device'))
        for name, payload, error in variants:
            with self.subTest(name=name):
                self.assertEqual(self.api('POST', '/catalogs', payload, status=422)['error'], error)
                self.api('GET', '/catalogs/2', status=404)
        self.assertEqual(self.catalog_payload(), original)
        stored = self.api('POST', '/catalogs', original)
        self.assertEqual(stored['catalog_id'], 2)
        self.assertEqual(stored['nodes'][0]['text'], '')

    def test_bootstrap_reopen(self):
        original = self.api('GET', '/catalogs/1')
        payload = self.catalog_payload()
        payload['nodes'][2]['text'] = '馆员的新说明。'
        added = self.api('POST', '/catalogs', payload)
        release, receipts, round_id = self.prepared()
        claim = self.choose(round_id, 'kept')
        self.museum.reopen(sample=True)
        self.assertEqual(self.api('GET', '/catalogs/1'), original)
        self.assertEqual(self.api('GET', f"/catalogs/{added['catalog_id']}"), added)
        self.assertEqual(self.api('GET', '/claims/kept'), claim)
        self.assertEqual(self.api('GET', '/areas/hall/open')['receipt_ids'], receipts)
        self.assertEqual(self.api('GET', f"/releases/{release['release_id']}"), release)
        self.api('GET', '/catalogs/3', status=404)

        with MuseumHarness(self.root / 'staff.sqlite3', sample=False) as staff:
            self.api('GET', '/catalogs/1', status=404, museum=staff)
            payload['area'] = {'area_id': 'staff', 'entrance_device': 'staff-in', 'junction_device': 'staff-j'}
            staff_catalog = self.api('POST', '/catalogs', payload, museum=staff)
            staff.reopen(sample=True)
            self.assertEqual(self.api('GET', '/catalogs/1', museum=staff), staff_catalog)
            self.api('GET', '/catalogs/2', status=404, museum=staff)
            self.api('GET', device_path('door', 'current'), status=409, museum=staff)

    def test_distance_prefix(self):
        release = self.release()
        self.assertEqual([[stop['distance_metres'] for stop in route['stops']] for route in release['routes']],
                         [[0, 4, 11], [0, 4, 13]])
        shown = self.show(release, 'entrance', 'distance')
        self.assertEqual([row['metres'] for row in shown['displayed']['frame']['entries']], [11, 13])

    def test_fork_proof(self):
        release = self.release()
        shown = self.show(release, 'junction', 'directions')
        expected = [
            {'route_id': 'A', 'label': '陶器线', 'next_node_id': 'X', 'next_title': '陶器柜'},
            {'route_id': 'B', 'label': '织物线', 'next_node_id': 'Y', 'next_title': '织物柜'},
        ]
        self.assertEqual(release['frames']['junction']['entries'], expected)
        self.assertEqual(shown['displayed']['frame']['entries'], expected)
        self.assertEqual(self.api('GET', device_path('fork', 'orders/directions')), shown)

    def test_missing_directed_edge(self):
        catalog = self.catalog_payload()
        catalog['connections'] = [
            {'from_node': 'J', 'to_node': 'E', 'metres': 4},
            {'from_node': 'J', 'to_node': 'X', 'metres': 7},
        ]
        version = self.api('POST', '/catalogs', catalog)
        body = self.route_payload(version['catalog_id'])
        body['routes'] = body['routes'][:1]
        result = self.api('POST', '/releases', body, status=422)
        self.assertEqual(result['error'], 'missing_directed_edge')
        self.api('GET', '/releases/1', status=404)
        self.api('GET', device_path('door', 'current'), status=404)
        self.assertEqual(self.release()['release_id'], 1)

    def test_route_shape(self):
        catalog = self.catalog_payload()
        catalog['connections'].append({'from_node': 'X', 'to_node': 'J', 'metres': 8})
        version = self.api('POST', '/catalogs', catalog)
        body = self.route_payload(version['catalog_id'])
        first, second = body['routes']
        cases = [
            ([], 'empty_release'),
            ([first, second | {'nodes': []}], 'empty_route'),
            ([first, second | {'route_id': 'A'}], 'duplicate_route'),
            ([first | {'nodes': ['E', 'J']}], 'ambiguous_junction'),
            ([first | {'nodes': ['X']}], 'ambiguous_junction'),
            ([first | {'nodes': ['E', 'J', 'X', 'J', 'Y']}], 'ambiguous_junction'),
        ]
        for routes, error in cases:
            with self.subTest(error=error, routes=routes):
                result = self.api('POST', '/releases', body | {'routes': routes}, status=422)
                self.assertEqual(result['error'], error)
                self.api('GET', '/releases/1', status=404)
        repeated = first | {'nodes': ['E', 'J', 'X', 'J', 'X']}
        valid = self.api('POST', '/releases', body | {'routes': [repeated]})
        self.assertEqual(valid['routes'][0]['junction_next'], 'X')
        self.assertEqual(valid['routes'][0]['total_metres'], 26)

    def test_mixed_releases_cannot_open(self):
        first, second = self.release(), self.release(only='B')
        entrance = self.show(first, 'entrance', 'first')
        junction = self.show(second, 'junction', 'second')
        self.open(first, {'entrance': entrance['receipt_id']}, status=409)
        self.open(first, {'entrance': entrance['receipt_id'], 'junction': junction['receipt_id']}, status=409)
        self.api('GET', '/areas/hall/open', status=404)
        self.api('GET', '/rounds/1', status=404)

    def test_stale_receipt(self):
        first, second = self.release(), self.release(only='B')
        old = self.load(first)
        new_junction = self.show(second, 'junction', 'replacement')
        self.assertEqual(self.api('GET', f"/receipts/{old['junction']}")['displayed']['release_id'], first['release_id'])
        self.assertEqual(self.api('GET', device_path('fork', 'current'))['receipt'], new_junction)
        self.open(first, old, status=409)
        self.api('GET', '/areas/hall/open', status=404)

    def test_device_scope(self):
        hall_release = self.release()
        hall_receipts = self.load(hall_release)
        payload = self.catalog_payload()
        payload['area'] = {'area_id': 'annex', 'entrance_device': 'annex-in', 'junction_device': 'annex-j'}
        annex_catalog = self.api('POST', '/catalogs', payload)
        annex_release = self.release(annex_catalog['catalog_id'])
        self.show(annex_release, 'junction', 'wrong-device', device='fork', area='annex', status=409)
        self.show(hall_release, 'junction', 'wrong-release', device='annex-j', area='annex', status=409)
        annex_receipts = self.load(annex_release, area='annex', devices=('annex-in', 'annex-j'))
        self.open(hall_release, hall_receipts | {'junction': annex_receipts['junction']}, status=409)
        self.open(hall_release, {'entrance': hall_receipts['junction'], 'junction': hall_receipts['entrance']}, status=409)
        self.api('GET', '/areas/hall/open', status=404)
        self.open(hall_release, hall_receipts)
        self.assertEqual(self.open(annex_release, annex_receipts, area='annex')['area_id'], 'annex')

    def test_double_open(self):
        release, receipts, round_id = self.prepared()
        self.open(release, receipts, status=409)
        self.assertEqual(self.api('GET', '/areas/hall/open')['round_id'], round_id)

    def test_display_retry_and_conflict(self):
        release = self.release()
        first = self.show(release, 'entrance', 'same')
        self.assertEqual(self.show(release, 'entrance', 'same'), first)
        changed = self.show_payload(release, 'entrance', 'same')
        changed['frame'] = deepcopy(changed['frame'])
        changed['frame']['entries'][0]['metres'] = 7
        self.api('POST', device_path('door', 'show'), changed, status=409)
        different = self.release()
        self.show(different, 'entrance', 'same', status=409)
        self.assertEqual(self.api('GET', device_path('door', 'current'))['receipt'], first)
        self.assertEqual(self.api('GET', device_path('door', 'orders/same')), first)

    def test_open_load_guard(self):
        release, receipts, _ = self.prepared()
        before = self.api('GET', device_path('door', 'current'))
        proposed = self.release(only='B')
        self.show(proposed, 'entrance', 'blocked', status=409)
        self.api('GET', device_path('door', 'orders/blocked'), status=404)
        self.assertEqual(self.api('GET', device_path('door', 'current')), before)
        self.assertEqual(self.show(release, 'entrance', 'load-entrance')['receipt_id'], receipts['entrance'])
        self.assertEqual(self.api('GET', device_path('door', 'current')), before)

    def test_transport_reopen(self):
        old, new = self.release(only='A'), self.release(only='B')
        held = self.museum.hold_show('door', self.show_payload(old, 'entrance', 'held'))
        held_path = device_path('door', 'orders/held')
        self.api('GET', held_path, status=404)
        new_body = self.show_payload(new, 'entrance', 'reply-lost')
        with self.museum.pause_readback():
            with self.assertRaises(ReplyUnavailable):
                self.museum.request('POST', device_path('door', 'show'), new_body, drop_success=True)
            with self.assertRaises(ReadbackUnavailable):
                self.museum.request('GET', device_path('door', 'orders/reply-lost'))
            self.assertEqual(self.api('GET', f"/releases/{new['release_id']}"), new)
        first = self.api('GET', device_path('door', 'orders/reply-lost'))
        self.assertEqual(first['displayed']['sequence'], 1)
        self.assertEqual(first['displayed']['frame'], new['frames']['entrance'])
        self.api('GET', held_path, status=404)
        self.api('GET', device_path('fork', 'current'), status=404)
        self.museum.reopen()
        self.assertEqual(self.api('GET', device_path('door', 'current'))['receipt'], first)
        self.assertEqual(self.show(new, 'entrance', 'reply-lost'), first)
        self.assertEqual(self.api('GET', device_path('door', 'current'))['displayed']['sequence'], 1)
        self.api('GET', held_path, status=404)
        status, arrived = held.deliver()
        self.assertEqual(status, 200)
        self.assertEqual(arrived['displayed']['sequence'], 2)
        self.assertEqual(arrived['displayed']['frame'], old['frames']['entrance'])
        self.assertEqual(self.api('GET', held_path), arrived)
        self.assertEqual(self.show(new, 'entrance', 'reply-lost'), first)
        changed = new_body | {'frame': old['frames']['entrance']}
        self.api('POST', device_path('door', 'show'), changed, status=409)
        self.assertEqual(self.api('GET', device_path('door', 'current'))['receipt'], arrived)
