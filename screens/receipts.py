import json

from festival_http import Problem, name, number


def _sequence(connection):
    return connection.execute('SELECT sequence FROM screen_state WHERE slot = 1').fetchone()[0]


def current_sequence(store):
    with store.read() as connection:
        sequence = _sequence(connection)
    return {'screen': store.screen_id, 'sequence': sequence}


def get_receipt(store, operation_id):
    operation_id = name(operation_id, '操作号')
    with store.read() as connection:
        record = connection.execute(
            'SELECT receipt FROM receipts WHERE operation_id = ?', (operation_id,),
        ).fetchone()
    if record is None:
        raise Problem(404, f'没有操作 {operation_id} 的原首执')
    return json.loads(record['receipt'])


def read_receipts(store, after, through):
    after = number(after, '开边界', minimum=0)
    through = number(through, '闭边界', minimum=0)
    with store.read() as connection:
        if not after <= through <= _sequence(connection):
            raise Problem(422, '区间须满足 0 ≤ 开边界 ≤ 闭边界 ≤ 当前序号')
        records = connection.execute(
            'SELECT receipt FROM receipts WHERE sequence > ? AND sequence <= ? ORDER BY sequence',
            (after, through),
        ).fetchall()
    return {
        'screen': store.screen_id, 'after': after, 'through': through,
        'receipts': [json.loads(record['receipt']) for record in records],
    }
