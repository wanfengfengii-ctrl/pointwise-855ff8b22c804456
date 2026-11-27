import json

from festival_http import database, encode


class RevisionArchive:
    def __init__(self, path):
        self.path = path
        with database(path, write=True) as connection:
            connection.execute('''
                CREATE TABLE IF NOT EXISTS revisions (
                    revision_id INTEGER PRIMARY KEY,
                    manuscript TEXT NOT NULL,
                    rows_json TEXT NOT NULL
                )
            ''')

    def append(self, manuscript, rows):
        with database(self.path, write=True) as connection:
            cursor = connection.execute(
                'INSERT INTO revisions (manuscript, rows_json) VALUES (?, ?)',
                (manuscript, encode(rows)),
            )
            revision_id = cursor.lastrowid
        return {
            'revision_id': revision_id, 'manuscript': manuscript,
            'row_count': len(rows), 'rows': rows,
        }

    def get(self, revision_id):
        with database(self.path) as connection:
            record = connection.execute(
                'SELECT manuscript, rows_json FROM revisions WHERE revision_id = ?',
                (revision_id,),
            ).fetchone()
        if record is None:
            return None
        rows = json.loads(record['rows_json'])
        return {
            'revision_id': revision_id, 'manuscript': record['manuscript'],
            'row_count': len(rows), 'rows': rows,
        }
