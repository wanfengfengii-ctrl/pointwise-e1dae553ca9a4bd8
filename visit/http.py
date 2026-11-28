import argparse
import json
import math
from contextlib import closing
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from catalog.areas import read_area, require_device_role
from catalog.bootstrap import initialize_sample_catalog
from catalog.revisions import freeze_catalog, read_catalog_revision
from closeout.archive import find_session_handover, read_handover
from closeout.closing import close_session
from display.orders import ShowOrder, submit_show_order
from display.receipts import find_order_receipt, read_receipt
from display.status import read_display_status
from edition.releases import freeze_release, read_release
from museum_core import MAX_RECORD_ID, Problem, connect_database, encode, initialize_database, transaction
from visit.claims import read_claim
from visit.guide import get_stop_guide
from visit.opening import open_area
from visit.route_choice import choose_route
from visit.sessions import find_open_session, read_session


def _number(segment):
    if segment.isascii() and segment.isdecimal() and len(segment) <= 19:
        number = int(segment)
        if 1 <= number <= MAX_RECORD_ID:
            return number
    raise Problem(404, 'not_found', 'record number does not exist')


def _found(value, code, detail):
    if value is None:
        raise Problem(404, code, detail)
    return value


def _finite_float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('non-finite JSON number')
    return result


def _reject_constant(value):
    raise ValueError(f'invalid JSON constant {value}')


class MuseumRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._handle('GET')

    def do_POST(self):
        self._handle('POST')

    def log_message(self, format, *args):
        # The local service leaves request logging to its caller.
        pass

    def _body(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0:
                raise ValueError('missing request body')
            raw = self.rfile.read(length).decode('utf-8')
            body = json.loads(raw, parse_float=_finite_float, parse_constant=_reject_constant)
            if not isinstance(body, dict):
                raise ValueError('expected an object')
        except (ValueError, OverflowError) as error:
            raise Problem(400, 'invalid_json', 'request body must be a UTF-8 JSON object') from error
        return body

    def _handle(self, method):
        try:
            try:
                path = urlsplit(self.path).path
                segments = [unquote(segment, errors='strict') for segment in path[1:].split('/')]
            except ValueError as error:
                raise Problem(400, 'invalid_path', 'request path cannot be decoded') from error
            body = self._body() if method == 'POST' else None
            with closing(self.server.connection_factory(self.server.database)) as connection:
                if method == 'GET':
                    with transaction(connection, write=False):
                        payload = self._dispatch(connection, method, segments, body)
                else:
                    payload = self._dispatch(connection, method, segments, body)
            status = 200
        except Problem as error:
            status = error.status
            payload = {'error': error.code, 'detail': error.detail}
        wire = encode(payload).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(wire)))
            self.end_headers()
            self.wfile.write(wire)
        except (BrokenPipeError, ConnectionResetError):
            # A lost reply does not affect a transaction that already committed.
            return

    def _dispatch(self, connection, method, segments, payload):
        match method, segments:
            case 'POST', ['catalogs']:
                with transaction(connection):
                    return asdict(freeze_catalog(connection, payload))
            case 'GET', ['catalogs', catalog]:
                return asdict(read_catalog_revision(connection, _number(catalog)))
            case 'POST', ['releases']:
                return asdict(freeze_release(connection, payload))
            case 'GET', ['releases', release]:
                return asdict(read_release(connection, _number(release)))
            case 'POST', ['areas', area, 'devices', device, 'show']:
                order = ShowOrder.from_payload(area, device, payload)
                return asdict(submit_show_order(connection, order))
            case 'GET', ['areas', area, 'devices', device, 'current']:
                require_device_role(read_area(connection, area), device)
                return asdict(_found(read_display_status(connection, device), 'frame_not_found', 'device has not shown a frame'))
            case 'GET', ['areas', area, 'devices', device, 'orders', order]:
                require_device_role(read_area(connection, area), device)
                receipt = find_order_receipt(connection, device, order)
                return asdict(_found(receipt, 'receipt_not_found', 'order has not produced a receipt'))
            case 'GET', ['receipts', receipt]:
                return asdict(_found(read_receipt(connection, _number(receipt)), 'receipt_not_found', 'receipt does not exist'))
            case 'POST', ['areas', area, 'open']:
                return open_area(connection, area, payload)
            case 'GET', ['areas', area, 'open']:
                return asdict(_found(find_open_session(connection, area), 'round_not_found', 'area has no open round'))
            case 'GET', ['rounds', round_id]:
                return asdict(read_session(connection, _number(round_id)))
            case 'POST', ['rounds', round_id, 'choose']:
                return asdict(choose_route(connection, _number(round_id), payload))
            case 'GET', ['claims', claim]:
                return asdict(_found(read_claim(connection, claim), 'claim_not_found', 'claim does not exist'))
            case 'GET', ['claims', claim, 'stops', node]:
                return asdict(get_stop_guide(connection, claim, node))
            case 'POST', ['rounds', round_id, 'close']:
                return close_session(connection, _number(round_id))
            case 'GET', ['rounds', round_id, 'report']:
                report = find_session_handover(connection, _number(round_id))
                return _found(report, 'report_not_found', 'round has no archived report')
            case 'GET', ['reports', report_id]:
                return read_handover(connection, _number(report_id))
            case _:
                raise Problem(404, 'not_found', 'unknown museum service path')


def create_server(database, port=0, *, sample=False, connection_factory=connect_database):
    initialize_database(database)
    if sample:
        with closing(connect_database(database)) as connection:
            initialize_sample_catalog(connection)
    server = ThreadingHTTPServer(('127.0.0.1', port), MuseumRequestHandler)
    server.database = database
    server.connection_factory = connection_factory
    return server


def main():
    parser = argparse.ArgumentParser(description='Run the local museum guide service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--sample', action='store_true')
    args = parser.parse_args()
    with create_server(args.db, args.port, sample=args.sample) as server:
        print(f'Museum guide listening on http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
