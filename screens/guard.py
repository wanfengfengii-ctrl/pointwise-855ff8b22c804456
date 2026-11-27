from festival_http import Problem, encode, name, number
from screens.local_state import frame_view, read_guard, read_state

_HEX_DIGITS = set('0123456789abcdef')


def _digest(value):
    if (not isinstance(value, str) or len(value) != 64
            or any(char not in _HEX_DIGITS for char in value)):
        raise Problem(422, '发行摘要须为 64 位十六进制小写')
    return value


def _operations(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 3:
        raise Problem(422, '接力操作清单须为一至三项')
    operations = []
    seen = set()
    for item in value:
        if not isinstance(item, dict) or set(item) != {'operation_id', 'page'}:
            raise Problem(422, '接力操作须含操作号及页号')
        operation_id = name(item['operation_id'], '操作号')
        if operation_id in seen:
            raise Problem(422, '接力操作号重复')
        page = item['page']
        if page is not None:
            page = number(page, '页号')
        seen.add(operation_id)
        operations.append({'operation_id': operation_id, 'page': page})
    return operations


def _guard_view(store, state, params):
    view = frame_view(store.screen_id, state['loaded'], state['frame'])
    view['sequence'] = state['sequence']
    view['guard'] = params
    return view


def acquire_guard(store, data):
    params = {
        'relay_id': name(data.get('relay_id'), '接力单号'),
        'release_id': number(data.get('release_id'), '发行号'),
        'release_digest': _digest(data.get('release_digest')),
        'page': number(data.get('page'), '页号'),
        'sequence': number(data.get('sequence'), '实显序号', minimum=0),
        'target_page': number(data.get('target_page'), '目标页号'),
        'operations': _operations(data.get('operations')),
    }
    with store.write() as connection:
        existing = read_guard(connection)
        if existing is not None:
            if existing['params'] == params:
                state = read_state(connection)
                return _guard_view(store, state, params)
            if existing['relay_id'] != params['relay_id']:
                raise Problem(409, '本屏已在另一接力保护中')
            raise Problem(409, '本屏接力保护参数与登记不符')
        state = read_state(connection)
        loaded = state['loaded']
        frame = state['frame']
        edition = None if loaded is None else loaded['edition']
        confirmed = (
            edition is not None
            and edition['release_id'] == params['release_id']
            and edition['digest'] == params['release_digest']
            and frame['kind'] == 'page'
            and frame['page'] == params['page']
            and state['sequence'] == params['sequence']
        )
        if not confirmed:
            raise Problem(409, '屏端现画与所审接力起点不符')
        if (not 1 <= params['target_page'] <= len(loaded['pages'])
                or params['target_page'] == params['page']):
            raise Problem(409, '接力目标页不可用')
        for operation in params['operations']:
            if operation['page'] not in (None, params['target_page']):
                raise Problem(422, '接力操作页号与目标不符')
        connection.execute(
            'INSERT INTO guard (slot, relay_id, params) VALUES (1, ?, ?)',
            (params['relay_id'], encode(params)),
        )
        return _guard_view(store, state, params)


def release_guard(store, relay_id):
    relay_id = name(relay_id, '接力单号')
    with store.write() as connection:
        existing = read_guard(connection)
        if existing is not None:
            if existing['relay_id'] != relay_id:
                raise Problem(409, '本屏接力保护属于另一单')
            connection.execute('DELETE FROM guard WHERE slot = 1')
    return {'screen': store.screen_id, 'guard': None}
