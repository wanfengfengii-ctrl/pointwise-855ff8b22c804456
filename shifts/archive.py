import json

from festival_http import Problem, database, encode


class ShiftArchive:
    def __init__(self, path):
        self.path = path
        with database(path, write=True) as connection:
            connection.execute('''
                CREATE TABLE IF NOT EXISTS shifts (
                    shift_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                )
            ''')

    def _read(self, connection, shift_id):
        record = connection.execute('SELECT payload FROM shifts WHERE shift_id = ?', (shift_id,)).fetchone()
        return None if record is None else json.loads(record['payload'])

    def _require(self, connection, shift_id):
        shift = self._read(connection, shift_id)
        if shift is None:
            raise Problem(404, f'没有展次 {shift_id}')
        return shift

    def _update(self, connection, shift):
        connection.execute(
            'UPDATE shifts SET payload = ? WHERE shift_id = ?',
            (encode(shift), shift['shift_id']),
        )

    def get(self, shift_id):
        with database(self.path) as connection:
            return self._read(connection, shift_id)

    def record_opening(self, shift_id, screens, starts):
        with database(self.path, write=True) as connection:
            existing = self._read(connection, shift_id)
            if existing is not None:
                if existing['screens'] != screens:
                    raise Problem(409, '展次号已登记另一对屏')
                return existing
            shift = {
                'shift_id': shift_id, 'screens': screens, 'starts': starts, 'cutoffs': {},
                'status': 'open', 'pending': None, 'handover': None,
            }
            connection.execute('INSERT INTO shifts VALUES (?, ?)', (shift_id, encode(shift)))
            return shift

    def record_cutoffs(self, shift_id, cutoffs):
        with database(self.path, write=True) as connection:
            shift = self._require(connection, shift_id)
            if shift['handover'] is None:
                before = dict(shift['cutoffs'])
                for screen, through in cutoffs.items():
                    if screen not in shift['cutoffs'] and through >= shift['starts'][screen]:
                        shift['cutoffs'][screen] = through
                if shift['cutoffs'] != before:
                    self._update(connection, shift)
            return shift

    def mark_pending(self, shift_id, reason):
        with database(self.path, write=True) as connection:
            shift = self._require(connection, shift_id)
            if shift['handover'] is None:
                shift['status'] = 'pending'
                shift['pending'] = reason
                self._update(connection, shift)
            return shift

    def save_handover(self, shift_id, material):
        with database(self.path, write=True) as connection:
            shift = self._require(connection, shift_id)
            if shift['handover'] is not None:
                return shift['handover']
            bounds = [(item['screen'], item['after'], item['through']) for item in material]
            expected = [
                (screen, shift['starts'][screen], shift['cutoffs'].get(screen))
                for screen in shift['screens']
            ]
            if bounds != expected or any(through is None for _, _, through in expected):
                raise Problem(409, '证据与本展次的固定收场边界不符')
            handover = {'shift_id': shift_id, 'status': 'sealed', 'screens': material}
            shift.update(status='sealed', pending=None, handover=handover)
            self._update(connection, shift)
            return handover
