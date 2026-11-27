import json
from contextlib import contextmanager

from festival_http import Problem, database, encode, name


def black_frame(loaded):
    return {
        'kind': 'black', 'page': None, 'rows': [],
        'edition': None if loaded is None else loaded['edition'],
        'column': None if loaded is None else loaded['column'],
    }


class ScreenStore:
    def __init__(self, path, screen_id):
        self.path = path
        self.screen_id = name(screen_id, '屏号')
        with self.write() as connection:
            connection.execute('''
                CREATE TABLE IF NOT EXISTS screen_state (
                    slot INTEGER PRIMARY KEY CHECK (slot = 1),
                    screen_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    loaded TEXT,
                    frame TEXT NOT NULL
                )
            ''')
            connection.execute('''
                CREATE TABLE IF NOT EXISTS receipts (
                    sequence INTEGER PRIMARY KEY,
                    operation_id TEXT NOT NULL UNIQUE,
                    request TEXT NOT NULL,
                    receipt TEXT NOT NULL
                )
            ''')
            connection.execute('''
                CREATE TABLE IF NOT EXISTS guard (
                    slot INTEGER PRIMARY KEY CHECK (slot = 1),
                    relay_id TEXT NOT NULL,
                    params TEXT NOT NULL
                )
            ''')
            connection.execute(
                'INSERT OR IGNORE INTO screen_state VALUES (1, ?, 0, NULL, ?)',
                (self.screen_id, encode(black_frame(None))),
            )
            saved_id = connection.execute('SELECT screen_id FROM screen_state').fetchone()[0]
            if saved_id != self.screen_id:
                raise Problem(409, f'数据库已绑定屏 {saved_id}')

    @contextmanager
    def read(self):
        with database(self.path) as connection:
            yield connection

    @contextmanager
    def write(self):
        with database(self.path, write=True) as connection:
            yield connection


def read_state(connection):
    record = connection.execute('SELECT sequence, loaded, frame FROM screen_state WHERE slot = 1').fetchone()
    return {
        'sequence': record['sequence'],
        'loaded': None if record['loaded'] is None else json.loads(record['loaded']),
        'frame': json.loads(record['frame']),
    }


def read_guard(connection):
    record = connection.execute('SELECT relay_id, params FROM guard WHERE slot = 1').fetchone()
    if record is None:
        return None
    return {'relay_id': record['relay_id'], 'params': json.loads(record['params'])}


def frame_view(screen_id, loaded, frame):
    return {
        'screen': screen_id, 'frame': frame,
        'available_pages': [] if loaded is None else [page['page'] for page in loaded['pages']],
    }
