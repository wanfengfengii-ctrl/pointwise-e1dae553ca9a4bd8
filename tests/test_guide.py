from tests.support import MuseumCase, emit_scenario


class GuideTests(MuseumCase):
    def test_frozen_text_after_catalog_change(self):
        original, _, round_id = self.prepared()
        claim = self.choose(round_id, 'reader')
        revised = self.catalog_payload()
        revised['nodes'][2]['text'] = '新版说明改为陈列用途。'
        revised['connections'][1]['metres'] = 9
        new_catalog = self.api('POST', '/catalogs', revised)
        draft = self.release(new_catalog['catalog_id'])
        before = self.api('GET', '/claims/reader/stops/J')
        stop = self.api('GET', '/claims/reader/stops/X')
        expected = {'text': '陶罐用于储水。', 'distance_metres': 11, 'next_node_id': None}
        actual = {key: stop[key] for key in expected}
        self.assertEqual(actual, expected)
        self.assertEqual(stop['release_id'], original['release_id'])
        self.assertEqual((before['distance_metres'], before['next_node_id']), (4, 'X'))
        self.assertEqual(self.choose(round_id, 'reader'), claim)
        lookup = self.api('GET', f"/catalogs/{new_catalog['catalog_id']}")
        downstream = {
            'new_text': lookup['nodes'][2]['text'], 'new_total': draft['routes'][0]['total_metres'],
            'old_claim_total': self.api('GET', '/claims/reader')['summary']['total_metres'],
        }
        downstream_expected = {'new_text': '新版说明改为陈列用途。', 'new_total': 13, 'old_claim_total': 11}
        self.assertEqual(downstream, downstream_expected)
        emit_scenario(
            'v5', inputs={'claim_id': 'reader', 'stop': 'X', 'old_legs': [4, 7], 'new_legs': [4, 9]},
            expected=expected, actual=actual, downstream_expected=downstream_expected, downstream_actual=downstream,
            code_paths=['catalog/revisions.py', 'edition/releases.py', 'visit/claims.py', 'visit/guide.py'],
            oracle='The original exhibit card stays attached to the original 4 + 7 metre route, while the new card uses 4 + 9.',
        )

    def test_off_route_stop(self):
        _, _, round_id = self.prepared()
        self.choose(round_id, 'visitor', 'A')
        self.assertEqual(self.api('GET', '/claims/visitor/stops/Y', status=404)['error'], 'stop_not_found')
        self.assertEqual(self.api('GET', '/claims/unknown/stops/X', status=404)['error'], 'claim_not_found')
        stop = self.api('GET', '/claims/visitor/stops/X')
        self.assertEqual((stop['text'], stop['distance_metres'], stop['next_node_id']), ('陶罐用于储水。', 11, None))

    def test_claim_identity(self):
        release, receipts, round_id = self.prepared()
        original = self.choose(round_id, 'repeat')
        self.assertEqual(self.choose(round_id, 'repeat'), original)
        self.assertEqual(self.choose(round_id, 'repeat', 'B', status=409)['error'], 'claim_conflict')
        self.assertEqual(self.choose(round_id, 'unaccepted', 'missing', status=404)['error'], 'route_not_found')
        self.api('GET', '/claims/unaccepted', status=404)
        self.assertEqual(self.close_round(round_id)['counts'], {'A': 1, 'B': 0})
        later = self.open(release, receipts)['round_id']
        self.choose(later, 'repeat', status=409)
        self.assertEqual(self.api('GET', '/claims/repeat'), original)

    def test_repeat_node(self):
        payload = self.catalog_payload()
        payload['nodes'].append({'node_id': 'K', 'title': '回廊', 'text': ''})
        payload['connections'].extend([
            {'from_node': 'X', 'to_node': 'K', 'metres': 2},
            {'from_node': 'K', 'to_node': 'X', 'metres': 3},
            {'from_node': 'X', 'to_node': 'Y', 'metres': 5},
        ])
        catalog = self.api('POST', '/catalogs', payload)
        body = self.route_payload(catalog['catalog_id'])
        body['routes'][0]['nodes'] = ['E', 'J', 'X', 'K', 'X']
        body['routes'][1]['nodes'] = ['E', 'J', 'X', 'K', 'X', 'Y']
        release = self.api('POST', '/releases', body)
        round_id = self.open(release, self.load(release))['round_id']
        claim = self.choose(round_id, 'terminal')
        self.assertEqual(
            [(stop['node_id'], stop['distance_metres']) for stop in claim['summary']['stops']],
            [('E', 0), ('J', 4), ('X', 11), ('K', 13), ('X', 16)],
        )
        self.choose(round_id, 'first', 'B')
        terminal = self.api('GET', '/claims/terminal/stops/X')
        first = self.api('GET', '/claims/first/stops/X')
        self.assertEqual((terminal['distance_metres'], terminal['next_node_id']), (16, None))
        self.assertEqual((first['distance_metres'], first['next_node_id']), (11, 'K'))
