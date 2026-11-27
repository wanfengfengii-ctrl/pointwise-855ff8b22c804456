import json
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class ScreenEvidenceUnavailable(Exception):
    def __init__(self, screen, reason):
        super().__init__(f'屏 {screen}：{reason}')
        self.screen = screen


class ScreenRefused(Exception):
    def __init__(self, screen, reason):
        super().__init__(f'屏 {screen}：{reason}')
        self.screen = screen


class DirectScreen(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


MAX_SEQUENCE = 2**63 - 1


def _get(clients, screen, route, params=None):
    address = clients.get(screen)
    if address is None:
        raise ScreenEvidenceUnavailable(screen, '未配置连接')
    url = address.rstrip('/') + route
    if params is not None:
        url += '?' + urlencode(params)
    opener = build_opener(ProxyHandler({}), DirectScreen())
    try:
        with opener.open(Request(url, headers={'Accept': 'application/json'}), timeout=3) as response:
            if response.status != 200 or response.headers.get_content_type() != 'application/json':
                raise ScreenEvidenceUnavailable(screen, '响应未确认屏端证据')
            data = json.load(response)
    except (OSError, HTTPException, ValueError) as exc:
        raise ScreenEvidenceUnavailable(screen, '未取得可读的屏端响应') from exc
    if not isinstance(data, dict) or data.get('screen') != screen:
        raise ScreenEvidenceUnavailable(screen, '响应的屏号不符')
    return data


def read_screen_sequence(clients, screen):
    data = _get(clients, screen, '/api/sequence')
    sequence = data.get('sequence')
    if type(sequence) is not int or not 0 <= sequence <= MAX_SEQUENCE:
        raise ScreenEvidenceUnavailable(screen, '原生序号无效')
    return sequence


def _post(clients, screen, route, body):
    address = clients.get(screen)
    if address is None:
        raise ScreenEvidenceUnavailable(screen, '未配置连接')
    payload = json.dumps(body, ensure_ascii=False).encode('utf-8')
    request = Request(
        address.rstrip('/') + route, data=payload,
        headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
    )
    opener = build_opener(ProxyHandler({}), DirectScreen())
    try:
        with opener.open(request, timeout=3) as response:
            if response.status != 200 or response.headers.get_content_type() != 'application/json':
                raise ScreenEvidenceUnavailable(screen, '响应未确认屏端证据')
            data = json.load(response)
    except HTTPError as exc:
        if exc.code == 409:
            reason = '屏端拒绝办理'
            try:
                payload = json.loads(exc.read())
                if isinstance(payload, dict) and isinstance(payload.get('error'), str):
                    reason = payload['error']
            except (ValueError, OSError):
                pass
            raise ScreenRefused(screen, reason) from exc
        raise ScreenEvidenceUnavailable(screen, '未取得可读的屏端响应') from exc
    except (OSError, HTTPException, ValueError) as exc:
        raise ScreenEvidenceUnavailable(screen, '未取得可读的屏端响应') from exc
    if not isinstance(data, dict) or data.get('screen') != screen:
        raise ScreenEvidenceUnavailable(screen, '响应的屏号不符')
    return data


def read_screen_frame(clients, screen):
    data = _get(clients, screen, '/api/frame')
    if not isinstance(data.get('frame'), dict) or not isinstance(data.get('available_pages'), list):
        raise ScreenEvidenceUnavailable(screen, '响应缺少现画或可选页')
    return data


def acquire_screen_guard(clients, screen, guard):
    return _post(clients, screen, '/api/guard', guard)


def release_screen_guard(clients, screen, relay_id):
    return _post(clients, screen, '/api/guard/release', {'relay_id': relay_id})


def display_on_screen(clients, screen, operation_id, release_id, page):
    return _post(clients, screen, '/api/display', {
        'operation_id': operation_id, 'release_id': release_id, 'page': page,
    })


def fetch_screen_receipts(clients, screen, after, through):
    data = _get(clients, screen, '/api/receipts', {'after': after, 'through': through})
    for field, expected in (('after', after), ('through', through)):
        if type(data.get(field)) is not int or data[field] != expected:
            raise ScreenEvidenceUnavailable(screen, '响应未确认所取区间')
    if not isinstance(data.get('receipts'), list):
        raise ScreenEvidenceUnavailable(screen, '响应缺少流水')
    return data['receipts']
