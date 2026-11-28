import json
import sqlite3
from contextlib import closing, contextmanager


MAX_RECORD_ID = (1 << 63) - 1


class Problem(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


def object_value(value, name):
    if not isinstance(value, dict):
        raise Problem(422, 'invalid_field', f'{name} must be an object')
    return value


def array_value(value, name):
    if not isinstance(value, list):
        raise Problem(422, 'invalid_field', f'{name} must be an array')
    return value


def text_value(value, name):
    if not isinstance(value, str):
        raise Problem(422, 'invalid_field', f'{name} must be text')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise Problem(422, 'invalid_field', f'{name} must be valid Unicode') from error
    return value


def identifier(value, name):
    value = text_value(value, name)
    if not value or value.strip() != value or '\x00' in value:
        raise Problem(422, 'invalid_field', f'{name} must be a nonblank identifier')
    return value


def record_number(value, name):
    if type(value) is not int or not 1 <= value <= MAX_RECORD_ID:
        raise Problem(422, 'invalid_field', f'{name} must be a positive record number')
    return value


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def connect_database(path, *, factory=sqlite3.Connection):
    connection = sqlite3.connect(path, timeout=10, isolation_level=None, factory=factory)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


@contextmanager
def transaction(connection, *, write=True):
    connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def initialize_database(path):
    with closing(connect_database(path)) as connection:
        connection.executescript('''
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS areas (
                area_id TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS area_devices (
                device_id TEXT PRIMARY KEY,
                area_id TEXT NOT NULL REFERENCES areas(area_id),
                role TEXT NOT NULL CHECK (role IN ('entrance', 'junction')),
                UNIQUE (area_id, role)
            );
            CREATE TABLE IF NOT EXISTS catalog_revisions (
                catalog_id INTEGER PRIMARY KEY,
                area_id TEXT NOT NULL REFERENCES areas(area_id),
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS releases (
                release_id INTEGER PRIMARY KEY,
                catalog_id INTEGER NOT NULL REFERENCES catalog_revisions(catalog_id),
                area_id TEXT NOT NULL REFERENCES areas(area_id),
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS display_receipts (
                receipt_id INTEGER PRIMARY KEY,
                device_id TEXT NOT NULL REFERENCES area_devices(device_id),
                order_id TEXT NOT NULL,
                area_id TEXT NOT NULL REFERENCES areas(area_id),
                role TEXT NOT NULL CHECK (role IN ('entrance', 'junction')),
                release_id INTEGER NOT NULL REFERENCES releases(release_id),
                sequence INTEGER NOT NULL CHECK (sequence > 0),
                frame TEXT NOT NULL,
                UNIQUE (device_id, order_id),
                UNIQUE (device_id, sequence)
            );
            CREATE TABLE IF NOT EXISTS current_frames (
                device_id TEXT PRIMARY KEY REFERENCES area_devices(device_id),
                receipt_id INTEGER NOT NULL UNIQUE REFERENCES display_receipts(receipt_id),
                area_id TEXT NOT NULL REFERENCES areas(area_id),
                role TEXT NOT NULL CHECK (role IN ('entrance', 'junction')),
                release_id INTEGER NOT NULL REFERENCES releases(release_id),
                sequence INTEGER NOT NULL CHECK (sequence > 0),
                frame TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                round_id INTEGER PRIMARY KEY,
                area_id TEXT NOT NULL REFERENCES areas(area_id),
                release_id INTEGER NOT NULL REFERENCES releases(release_id),
                entrance_receipt_id INTEGER NOT NULL REFERENCES display_receipts(receipt_id),
                junction_receipt_id INTEGER NOT NULL REFERENCES display_receipts(receipt_id),
                state TEXT NOT NULL CHECK (state IN ('open', 'closed'))
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_open_session_per_area
                ON sessions(area_id) WHERE state = 'open';
            CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY,
                round_id INTEGER NOT NULL REFERENCES sessions(round_id),
                release_id INTEGER NOT NULL REFERENCES releases(release_id),
                route_id TEXT NOT NULL,
                summary TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS claims_by_round ON claims(round_id);
            CREATE TABLE IF NOT EXISTS handovers (
                report_id INTEGER PRIMARY KEY,
                round_id INTEGER NOT NULL UNIQUE REFERENCES sessions(round_id),
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value INTEGER NOT NULL
            );
            COMMIT;
        ''')
