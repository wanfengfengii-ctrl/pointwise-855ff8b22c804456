import json
import re
import sqlite3
from contextlib import closing, contextmanager
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit


class Problem(Exception):
    def __init__(self, status, message, details=None):
        super().__init__(message)
        self.status = status
        self.details = details


@contextmanager
def database(path, *, write=False):
    with closing(sqlite3.connect(path, timeout=5, isolation_level=None)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def number(value, label, minimum=1):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,19}', value):
        value = int(value)
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise Problem(422, f'{label}须为不小于 {minimum} 的整数')
    return value


def name(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[\w.-]{1,80}', value):
        raise Problem(422, f'{label}须为 1 至 80 位字母、数字、下划线、点或连字符')
    return value


def h(value):
    return escape(str(value), quote=True)


def link(path, label, **fields):
    url = f'{path}?{urlencode(fields)}' if fields else path
    return f'<a href="{h(url)}">{h(label)}</a>'


def pretty(value):
    return '<pre>' + h(json.dumps(value, ensure_ascii=False, indent=2)) + '</pre>'


def fields(raw):
    values = parse_qs(raw, keep_blank_values=True, max_num_fields=24)
    if any(len(items) != 1 for items in values.values()):
        raise Problem(422, '同一字段只能提交一次')
    return {key: items[0] for key, items in values.items()}


def form_json(data, key):
    value = data.get(key)
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError as exc:
            raise Problem(422, f'{key} 须为有效的 JSON') from exc
    return value


def document(title, content):
    return (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{h(title)}</title><link rel="stylesheet" href="/festival.css">'
        f'<header>{link("/", title)}</header><main>{content}</main></html>'
    )


def create_server(address, title, dispatch):
    stylesheet = Path(__file__).with_name('static') / 'festival.css'

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.handle_request()

        def do_POST(self):
            self.handle_request()

        def handle_request(self):
            target = urlsplit(self.path)
            if self.command == 'GET' and target.path == '/festival.css':
                self.send_body(200, 'text/css; charset=utf-8', stylesheet.read_bytes())
                return
            api = target.path.startswith('/api/')
            path = target.path[4:] if api else target.path
            try:
                data = self.read_data(target.query)
                status, result = dispatch(self.command, path, data, api)
            except Problem as exc:
                status = exc.status
                result = {'error': str(exc)}
                if exc.details is not None:
                    result['details'] = exc.details
                if not api:
                    result = f'<h1>{h(str(exc))}</h1>' + (
                        pretty(exc.details) if exc.details is not None else ''
                    ) + f'<p>{link("/", "返回工作台")}</p>'
            if api:
                kind, payload = 'application/json', encode(result)
            else:
                kind, payload = 'text/html', document(title, result)
            self.send_body(status, kind + '; charset=utf-8', payload.encode('utf-8'))

        def read_data(self, query):
            try:
                if self.command == 'GET':
                    return fields(query)
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 4_000_000:
                    raise Problem(422, '请求正文为空或超出大小上限')
                body = self.rfile.read(size).decode('utf-8')
                content_type = self.headers.get_content_type()
                if content_type == 'application/json':
                    data = json.loads(body)
                    if not isinstance(data, dict):
                        raise Problem(422, 'JSON 请求须为对象')
                    return data
                if content_type == 'application/x-www-form-urlencoded':
                    return fields(body)
                raise Problem(415, '请提交 JSON 或网页表单')
            except (ValueError, UnicodeError) as exc:
                raise Problem(400, '请求编码或正文无效') from exc

        def send_body(self, status, content_type, body):
            try:
                self.send_response(status)
                self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                return

        def log_message(self, format, *args):
            return

    return ThreadingHTTPServer(address, Handler)
