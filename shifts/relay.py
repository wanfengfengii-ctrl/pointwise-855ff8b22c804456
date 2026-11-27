from threading import Lock

from festival_http import Problem, name, number
from shifts.screen_client import (
    ScreenEvidenceUnavailable, ScreenRefused, acquire_screen_guard, display_on_screen,
    read_screen_frame, read_screen_sequence, release_screen_guard,
)

_HEX_DIGITS = set('0123456789abcdef')
FIRST_CHOICES = ('primary', 'secondary')
STEP_COUNT = 3
_UNSET = object()
_SUBMIT_LOCK = Lock()


def _digest(value):
    if (not isinstance(value, str) or len(value) != 64
            or any(char not in _HEX_DIGITS for char in value)):
        raise Problem(422, '发行摘要须为 64 位十六进制小写')
    return value


def step_operation_id(relay_id, index):
    return f'{relay_id}.relay.{index}'


def normalize_request(data):
    request = {
        'relay_id': name(data.get('relay_id'), '接力单号'),
        'primary': name(data.get('primary'), '主屏号'),
        'secondary': name(data.get('secondary'), '侧屏号'),
        'release_id': number(data.get('release_id'), '发行号'),
        'release_digest': _digest(data.get('release_digest')),
        'old_page': number(data.get('old_page'), '旧页号'),
        'primary_sequence': number(data.get('primary_sequence'), '主屏实显序号', minimum=0),
        'secondary_sequence': number(data.get('secondary_sequence'), '侧屏实显序号', minimum=0),
        'target_page': number(data.get('target_page'), '目标页号'),
    }
    if request['primary'] == request['secondary']:
        raise Problem(422, '接力须指定两个不同的屏')
    if request['target_page'] == request['old_page']:
        raise Problem(422, '目标页须与旧页不同')
    first = data.get('first')
    if first not in (None, ''):
        if first not in FIRST_CHOICES:
            raise Problem(422, '先暂黑屏须为 primary 或 secondary')
        request['first'] = first
    for index in range(1, STEP_COUNT + 1):
        name(step_operation_id(request['relay_id'], index), '派生操作号')
    return request


def preview_start(clients, primary, secondary):
    primary = name(primary, '主屏号')
    secondary = name(secondary, '侧屏号')
    if primary == secondary:
        raise Problem(422, '接力须指定两个不同的屏')
    if primary not in clients or secondary not in clients:
        raise Problem(422, '请指定值班台已配置的屏')
    try:
        views = {screen: read_screen_frame(clients, screen) for screen in (primary, secondary)}
        sequences = {screen: read_screen_sequence(clients, screen) for screen in (primary, secondary)}
    except ScreenEvidenceUnavailable as exc:
        raise Problem(409, '接力起点暂时查不实', {'reason': str(exc)}) from exc
    frames = {}
    for screen in (primary, secondary):
        frame = views[screen]['frame']
        edition = frame.get('edition')
        if (frame.get('kind') != 'page' or type(frame.get('page')) is not int
                or not isinstance(edition, dict)
                or type(edition.get('release_id')) is not int
                or not isinstance(edition.get('digest'), str)):
            raise Problem(409, '接力起点暂时查不实', {'reason': f'屏 {screen} 现画未确认'})
        frames[screen] = frame
    primary_edition = frames[primary]['edition']
    secondary_edition = frames[secondary]['edition']
    compatible = (
        frames[primary]['page'] == frames[secondary]['page']
        and primary_edition['release_id'] == secondary_edition['release_id']
        and primary_edition['digest'] == secondary_edition['digest']
        and frames[primary].get('column') == 'original'
        and frames[secondary].get('column') == 'translation'
    )
    if not compatible:
        raise Problem(409, '两屏现画不满足接力起点')
    available = sorted(set(views[primary]['available_pages']) & set(views[secondary]['available_pages']))
    return {
        'primary': primary,
        'secondary': secondary,
        'release_id': primary_edition['release_id'],
        'release_digest': primary_edition['digest'],
        'old_page': frames[primary]['page'],
        'primary_sequence': sequences[primary],
        'secondary_sequence': sequences[secondary],
        'available_pages': available,
    }


def get_relay(archive, relay_id):
    relay_id = name(relay_id, '接力单号')
    order = archive.get(relay_id)
    if order is None:
        raise Problem(404, f'没有接力单 {relay_id}')
    return order


def submit_relay(archive, clients, data):
    request = normalize_request(data)
    if request['primary'] not in clients or request['secondary'] not in clients:
        raise Problem(422, '请指定值班台已配置的屏')
    with _SUBMIT_LOCK:
        order = archive.get(request['relay_id'])
        if order is not None and order['request'] != request:
            raise Problem(409, '接力单号已登记不同参数')
        if order is None:
            busy = archive.pending_involving((request['primary'], request['secondary']))
            if busy is not None:
                raise Problem(409, '同对屏另一接力在办', {'relay_id': busy['relay_id']})
            order = archive.register(request)
        if order['status'] == 'completed':
            return 200, order
        if order['status'] == 'rejected':
            return 409, order
        order = _orchestrate(archive, clients, order)
        return {'pending': 202, 'completed': 200, 'rejected': 409}[order['status']], order


def _save(archive, order, *, status=None, reason=_UNSET, steps=None):
    order = dict(order)
    if status is not None:
        order['status'] = status
    if reason is not _UNSET:
        order['reason'] = reason
    if steps is not None:
        order['steps'] = steps
    return archive.save(order)


def _return_guards(clients, screens, relay_id):
    returned = True
    for screen in screens:
        try:
            release_screen_guard(clients, screen, relay_id)
        except (ScreenEvidenceUnavailable, ScreenRefused):
            returned = False
    return returned


def _check_receipt(receipt, screen, operation_id, page, sequence, request):
    frame = receipt.get('frame') if isinstance(receipt, dict) else None
    edition = frame.get('edition') if isinstance(frame, dict) else None
    if page is None:
        page_ok = isinstance(frame, dict) and frame.get('kind') == 'black' and frame.get('page') is None
    else:
        page_ok = isinstance(frame, dict) and frame.get('kind') == 'page' and frame.get('page') == page
    if (not isinstance(receipt, dict)
            or receipt.get('screen') != screen
            or receipt.get('operation_id') != operation_id
            or receipt.get('sequence') != sequence
            or not page_ok
            or not isinstance(edition, dict)
            or edition.get('release_id') != request['release_id']
            or edition.get('digest') != request['release_digest']):
        return '屏端首执与接力步骤不符'
    return None


def _conclude(archive, clients, order, pending_reason):
    request = order['request']
    screens = (request['primary'], request['secondary'])
    for screen in screens:
        try:
            view = read_screen_frame(clients, screen)
        except ScreenEvidenceUnavailable as exc:
            return _save(archive, order, status='pending', reason=str(exc))
        frame = view['frame']
        edition = frame.get('edition')
        if (frame.get('kind') != 'page' or frame.get('page') != request['target_page']
                or not isinstance(edition, dict)
                or edition.get('release_id') != request['release_id']
                or edition.get('digest') != request['release_digest']):
            return _save(archive, order, status='pending', reason=pending_reason)
    if not _return_guards(clients, screens, request['relay_id']):
        return _save(archive, order, status='pending', reason='保护归还未核实')
    return _save(archive, order, status='completed', reason=None)


def _orchestrate(archive, clients, order):
    request = order['request']
    relay_id = request['relay_id']
    primary, secondary = request['primary'], request['secondary']
    first_screen = primary if request.get('first') == 'primary' else secondary
    other_screen = secondary if first_screen == primary else primary
    sequences = {primary: request['primary_sequence'], secondary: request['secondary_sequence']}
    target_page = request['target_page']
    plan = [(first_screen, None), (other_screen, target_page), (first_screen, target_page)]
    acquired = []
    for screen in (primary, secondary):
        guard = {
            'relay_id': relay_id,
            'release_id': request['release_id'],
            'release_digest': request['release_digest'],
            'page': request['old_page'],
            'sequence': sequences[screen],
            'target_page': target_page,
            'operations': [
                {'operation_id': step_operation_id(relay_id, index), 'page': page}
                for index, (plan_screen, page) in enumerate(plan, 1)
                if plan_screen == screen
            ],
        }
        try:
            acquire_screen_guard(clients, screen, guard)
            acquired.append(screen)
        except ScreenRefused as exc:
            if order['steps']:
                return _conclude(archive, clients, order, f'屏端确认与已核实步骤不符：{exc}')
            if not _return_guards(clients, acquired, relay_id):
                return _save(archive, order, status='pending', reason=f'拒办待核：{exc}；保护归还未核实')
            return _save(archive, order, status='rejected', reason=str(exc))
        except ScreenEvidenceUnavailable as exc:
            return _save(archive, order, status='pending', reason=str(exc))
    steps = list(order['steps'])
    for index in range(len(steps), STEP_COUNT):
        screen, page = plan[index]
        operation_id = step_operation_id(relay_id, index + 1)
        expected = sequences[screen] + (2 if index == STEP_COUNT - 1 else 1)
        try:
            receipt = display_on_screen(clients, screen, operation_id, request['release_id'], page)
        except (ScreenEvidenceUnavailable, ScreenRefused) as exc:
            return _save(archive, order, status='pending', reason=str(exc))
        problem = _check_receipt(receipt, screen, operation_id, page, expected, request)
        if problem is not None:
            return _save(archive, order, status='pending', reason=problem)
        steps.append(receipt)
        order = _save(archive, order, steps=steps)
    return _conclude(archive, clients, order, '两屏到达目标未核实')
