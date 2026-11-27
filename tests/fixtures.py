import json
import unittest
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode, urlsplit

from proofs.forms import serve_editorial
from screens.workbench import serve_screen
from shifts.workbench import serve_shifts


class ManualClock:
    def __init__(self):
        self.elapsed = 0

    def __call__(self):
        return self.elapsed

    def advance(self, seconds):
        if seconds < 0:
            raise ValueError('elapsed time must increase')
        self.elapsed += seconds


def request(base, path, body=None, *, form=False):
    target = urlsplit(base)
    headers = {}
    if body is not None:
        if form:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
            body = urlencode(body).encode('utf-8')
        else:
            headers['Content-Type'] = 'application/json'
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
    method = 'GET' if body is None else 'POST'
    with closing(HTTPConnection(target.hostname, target.port, timeout=5)) as connection:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        payload = response.read().decode('utf-8')
        if response.headers.get_content_type() == 'application/json':
            payload = json.loads(payload)
        return response.status, payload


class LiveServer:
    def __init__(self, server):
        self.server = server
        self.url = f'http://127.0.0.1:{server.server_port}'
        self.thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()


class ReplyGate:
    """Forward real requests, optionally discarding the upstream reply after completion."""

    def __init__(self, target):
        self.target = target
        self.drop_paths = set()
        self.discarded = []
        gate = self

        class Relay(BaseHTTPRequestHandler):
            def do_GET(self):
                self.relay()

            def do_POST(self):
                self.relay()

            def relay(self):
                remote = urlsplit(gate.target)
                length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(length) if length else None
                headers = {}
                if body is not None:
                    headers['Content-Type'] = self.headers['Content-Type']
                try:
                    with closing(HTTPConnection(remote.hostname, remote.port, timeout=3)) as connection:
                        connection.request(self.command, self.path, body=body, headers=headers)
                        reply = connection.getresponse()
                        payload = reply.read()
                except (OSError, HTTPException):
                    self.close_connection = True
                    return
                path = urlsplit(self.path).path
                if path in gate.drop_paths:
                    gate.discarded.append((path, reply.status))
                    self.close_connection = True
                    return
                self.send_response(reply.status)
                self.send_header('Content-Type', reply.headers['Content-Type'])
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format, *args):
                return

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Relay)


class FestivalFixture:
    def __init__(self, path):
        self.path = Path(path)
        self.servers = {}
        self.gates = {}
        self.clock = ManualClock()

    def start(self, key, server):
        if key in self.servers:
            server.server_close()
            raise ValueError(f'{key} is already running')
        live = LiveServer(server)
        self.servers[key] = live
        return live.url

    def url(self, key):
        return self.servers[key].url

    def stop(self, key):
        live = self.servers.pop(key, None)
        if live is not None:
            live.stop()

    def stop_all(self):
        for key in reversed(tuple(self.servers)):
            self.stop(key)

    def editor(self):
        return self.start('editor', serve_editorial(self.path / 'editorial.sqlite'))

    def screen(self, screen):
        url = self.start(screen, serve_screen(self.path / f'{screen}.sqlite', screen))
        if screen in self.gates:
            self.gates[screen].target = url
        return url

    def gate(self, screen):
        gate = ReplyGate(self.url(screen))
        self.start(screen + '-gate', gate.server)
        self.gates[screen] = gate
        return gate

    def shifts(self, clients):
        return self.start('shifts', serve_shifts(self.path / 'shifts.sqlite', clients))


def sample():
    path = Path(__file__).resolve().parents[1] / 'samples' / 'lines.json'
    return json.loads(path.read_text(encoding='utf-8'))


def scenario(case_id, input_data, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    record = {
        'case_id': case_id, 'input': input_data, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': code_paths, 'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=False, separators=(',', ':')), flush=True)


class FestivalTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.festival = FestivalFixture(temp.name)
        self.addCleanup(self.festival.stop_all)
        self.festival.editor()

    def call(self, target, path, body=None, *, status=200, form=False):
        actual, payload = request(self.festival.url(target), path, body, form=form)
        self.assertEqual(actual, status, payload)
        return payload

    def revision(self, draft=None):
        return self.call('editor', '/api/revision', sample() if draft is None else draft, status=201)

    def proof(self, revision, **fields):
        return self.call('editor', '/api/proof', {'revision_id': revision['revision_id'], **fields}, status=201)

    def release(self, proof):
        return self.call('editor', '/api/release', {'proof_id': proof['proof_id']}, status=201)

    def issued_sample(self):
        return self.release(self.proof(self.revision()))

    def load(self, screen, bundle, column):
        return self.call(screen, '/api/load', {'bundle': bundle, 'column': column})

    def show(self, screen, operation_id, bundle, page, *, status=200):
        return self.call(screen, '/api/display', {
            'operation_id': operation_id, 'release_id': bundle['release_id'], 'page': page,
        }, status=status)
