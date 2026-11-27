import json

from festival_http import Problem, encode, name, number
from screens.local_state import black_frame, frame_view, read_guard, read_state


def apply_display(store, operation_id, release_id, page):
    operation_id = name(operation_id, '操作号')
    release_id = number(release_id, '发行号')
    if page is not None:
        page = number(page, '页号')
    request = {'release_id': release_id, 'page': page}
    with store.write() as connection:
        previous = connection.execute(
            'SELECT request, receipt FROM receipts WHERE operation_id = ?', (operation_id,),
        ).fetchone()
        if previous is not None:
            if json.loads(previous['request']) != request:
                raise Problem(409, '操作号已用于不同参数')
            return json.loads(previous['receipt'])
        state = read_state(connection)
        guard = read_guard(connection)
        if guard is not None:
            params = guard['params']
            planned = {operation['operation_id']: operation['page'] for operation in params['operations']}
            if (release_id != params['release_id'] or operation_id not in planned
                    or planned[operation_id] != page):
                raise Problem(409, '本屏接力保护中，暂不受理该出画')
        loaded = state['loaded']
        if loaded is None or loaded['edition']['release_id'] != release_id:
            raise Problem(409, '该屏未装载请求的发行')
        if page is None:
            frame = black_frame(loaded)
        elif page > len(loaded['pages']):
            raise Problem(409, '该页未装载')
        else:
            frame = loaded['pages'][page - 1]
        sequence = state['sequence'] + 1
        receipt = {
            'screen': store.screen_id, 'sequence': sequence,
            'operation_id': operation_id, 'frame': frame,
        }
        connection.execute(
            'INSERT INTO receipts (sequence, operation_id, request, receipt) VALUES (?, ?, ?, ?)',
            (sequence, operation_id, encode(request), encode(receipt)),
        )
        connection.execute(
            'UPDATE screen_state SET sequence = ?, frame = ? WHERE slot = 1',
            (sequence, encode(frame)),
        )
    return receipt


def read_frame(store):
    with store.read() as connection:
        state = read_state(connection)
    return frame_view(store.screen_id, state['loaded'], state['frame'])
