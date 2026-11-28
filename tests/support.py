import json
import sqlite3
import unittest
from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import dataclass
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from urllib.parse import quote

from museum_core import connect_database
from visit.http import create_server


class ReplyUnavailable(Exception):
    """The fixture discarded a successful reply after device processing."""


class ReadbackUnavailable(Exception):
    """The fixture withheld a device read request."""


def device_path(device, tail, area='hall'):
    return f'/areas/{quote(area, safe="")}/devices/{quote(device, safe="")}/{tail}'


@dataclass
class HeldRequest:
    harness: 'MuseumHarness'
    path: str
    body: dict

    def deliver(self):
        return self.harness.request('POST', self.path, self.body)


class MuseumHarness:
    def __init__(self, database, *, sample=True, connection_factory=connect_database):
        self.database = database
        self.sample = sample
        self.connection_factory = connection_factory
        self.server = None
        self.thread = None
        self._reads_paused = False

    def start(self):
        self.server = create_server(self.database, sample=self.sample, connection_factory=self.connection_factory)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        self.thread.start()
        return self

    def close(self):
        if self.server is None:
            return
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise RuntimeError('museum fixture server did not stop')
        self.server = None

    def reopen(self, *, sample=None):
        self.close()
        if sample is not None:
            self.sample = sample
        return self.start()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exception):
        self.close()

    @contextmanager
    def pause_readback(self):
        prior = self._reads_paused
        self._reads_paused = True
        try:
            yield
        finally:
            self._reads_paused = prior

    def hold_show(self, device, body, *, area='hall'):
        return HeldRequest(self, device_path(device, 'show', area), deepcopy(body))

    def request(self, method, path, body=None, *, drop_success=False):
        if method == 'GET' and self._reads_paused and ('/devices/' in path or path.startswith('/receipts/')):
            raise ReadbackUnavailable(path)
        wire = None if body is None else json.dumps(body).encode('utf-8')
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=12)) as client:
            client.request(method, path, body=wire, headers={'Content-Type': 'application/json'})
            with client.getresponse() as response:
                if 200 <= response.status < 300 and drop_success:
                    raise ReplyUnavailable(path)
                return response.status, json.loads(response.read())


class _GatedConnection(sqlite3.Connection):
    gate: 'WriteGate'

    def execute(self, sql, parameters=()):
        if sql == 'BEGIN IMMEDIATE':
            self.gate.arrived.set()
            if not self.gate.resume.wait(10):
                raise TimeoutError('write gate was not released')
        return super().execute(sql, parameters)


class WriteGate:
    def __init__(self):
        self.arrived = Event()
        self.resume = Event()

    def connect(self, path):
        connection = connect_database(path, factory=_GatedConnection)
        connection.gate = self
        return connection


class MuseumCase(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.root = Path(temp)
        self.museum = self.enterContext(MuseumHarness(self.root / 'museum.sqlite3'))

    def api(self, method, path, body=None, *, status=200, museum=None):
        harness = self.museum if museum is None else museum
        observed, payload = harness.request(method, path, body)
        self.assertEqual(observed, status, payload)
        return payload

    def catalog_payload(self):
        catalog = self.api('GET', '/catalogs/1')
        del catalog['catalog_id']
        return catalog

    def route_payload(self, catalog_id=1):
        return {
            'catalog_id': catalog_id,
            'junction_id': 'J',
            'routes': [
                {'route_id': 'A', 'label': '陶器线', 'nodes': ['E', 'J', 'X']},
                {'route_id': 'B', 'label': '织物线', 'nodes': ['E', 'J', 'Y']},
            ],
        }

    def release(self, catalog_id=1, only=None):
        payload = self.route_payload(catalog_id)
        if only is not None:
            payload['routes'] = [route for route in payload['routes'] if route['route_id'] == only]
        return self.api('POST', '/releases', payload)

    def show_payload(self, release, role, order):
        return {'release_id': release['release_id'], 'order_id': order, 'frame': release['frames'][role]}

    def show(self, release, role, order, *, device=None, area='hall', status=200):
        if device is None:
            device = {'entrance': 'door', 'junction': 'fork'}[role]
        return self.api('POST', device_path(device, 'show', area), self.show_payload(release, role, order), status=status)

    def load(self, release, *, area='hall', devices=('door', 'fork'), prefix='load'):
        return {
            role: self.show(release, role, f'{prefix}-{role}', device=device, area=area)['receipt_id']
            for role, device in zip(('entrance', 'junction'), devices, strict=True)
        }

    def open(self, release, receipts, *, area='hall', status=200):
        return self.api('POST', f'/areas/{area}/open', {
            'release_id': release['release_id'], 'receipts': receipts,
        }, status=status)

    def prepared(self):
        release = self.release()
        receipts = self.load(release)
        return release, receipts, self.open(release, receipts)['round_id']

    def choose(self, round_id, claim_id, route_id='A', *, status=200):
        return self.api('POST', f'/rounds/{round_id}/choose', {
            'claim_id': claim_id, 'route_id': route_id,
        }, status=status)

    def close_round(self, round_id, *, status=200):
        return self.api('POST', f'/rounds/{round_id}/close', {}, status=status)


def emit_scenario(case_id, *, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    record = {
        'case_id': case_id,
        'input': inputs,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=False, sort_keys=True), flush=True)
