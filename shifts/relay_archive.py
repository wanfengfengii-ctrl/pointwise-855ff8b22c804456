import json

from festival_http import database, encode


class RelayArchive:
    def __init__(self, path):
        self.path = path
        with database(path, write=True) as connection:
            connection.execute('''
                CREATE TABLE IF NOT EXISTS relays (
                    relay_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                )
            ''')

    def get(self, relay_id):
        with database(self.path) as connection:
            record = connection.execute(
                'SELECT payload FROM relays WHERE relay_id = ?', (relay_id,),
            ).fetchone()
        return None if record is None else json.loads(record['payload'])

    def pending_involving(self, screens):
        screens = set(screens)
        with database(self.path) as connection:
            records = connection.execute('SELECT payload FROM relays').fetchall()
        for record in records:
            order = json.loads(record['payload'])
            if order['status'] != 'pending':
                continue
            request = order['request']
            if {request['primary'], request['secondary']} & screens:
                return order
        return None

    def register(self, request):
        order = {
            'relay_id': request['relay_id'], 'request': request,
            'status': 'pending', 'steps': [], 'reason': None,
        }
        with database(self.path, write=True) as connection:
            connection.execute('INSERT INTO relays VALUES (?, ?)', (request['relay_id'], encode(order)))
        return order

    def save(self, order):
        with database(self.path, write=True) as connection:
            connection.execute(
                'UPDATE relays SET payload = ? WHERE relay_id = ?',
                (encode(order), order['relay_id']),
            )
        return order
