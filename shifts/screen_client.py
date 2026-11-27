import json
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class ScreenEvidenceUnavailable(Exception):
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


def fetch_screen_receipts(clients, screen, after, through):
    data = _get(clients, screen, '/api/receipts', {'after': after, 'through': through})
    for field, expected in (('after', after), ('through', through)):
        if type(data.get(field)) is not int or data[field] != expected:
            raise ScreenEvidenceUnavailable(screen, '响应未确认所取区间')
    if not isinstance(data.get('receipts'), list):
        raise ScreenEvidenceUnavailable(screen, '响应缺少流水')
    return data['receipts']
