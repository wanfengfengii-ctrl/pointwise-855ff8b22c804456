import json

from festival_http import database, encode


class ReleaseArchive:
    def __init__(self, path):
        self.path = path
        with database(path, write=True) as connection:
            connection.execute('''
                CREATE TABLE IF NOT EXISTS releases (
                    release_id INTEGER PRIMARY KEY,
                    payload TEXT NOT NULL
                )
            ''')

    def append(self, make_bundle):
        with database(self.path, write=True) as connection:
            release_id = connection.execute(
                'SELECT COALESCE(MAX(release_id), 0) + 1 FROM releases',
            ).fetchone()[0]
            bundle = make_bundle(release_id)
            connection.execute(
                'INSERT INTO releases (release_id, payload) VALUES (?, ?)',
                (release_id, encode(bundle)),
            )
        return bundle

    def get(self, release_id):
        with database(self.path) as connection:
            record = connection.execute(
                'SELECT payload FROM releases WHERE release_id = ?', (release_id,),
            ).fetchone()
        return None if record is None else json.loads(record['payload'])
