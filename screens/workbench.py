from festival_http import Problem, create_server, form_json, h, link, pretty
from screens.display import apply_display, read_frame
from screens.guard import acquire_guard, release_guard
from screens.load import load_screen
from screens.local_state import ScreenStore, read_guard
from screens.receipts import current_sequence, get_receipt, read_receipts


LOAD_FORM = '''
<section><h2>装载发行</h2><form action="/load" method="post">
<label>冻结原件 JSON<textarea name="bundle" rows="6" required></textarea></label>
<label>所显栏位<select name="column"><option value="original">原文</option>
<option value="translation">译文</option></select></label><button>装载</button>
</form></section>
<section><h2>查询原首执</h2><form action="/receipt" method="get">
<label>操作号<input name="operation_id" required></label><button>查原单</button>
</form></section>
'''


def render_screen(view):
    frame = view['frame']
    headings = [f'<h1>屏 {h(view["screen"])} · 现画</h1>']
    if frame['kind'] == 'black':
        headings.append('<div class="blackout">黑屏</div>')
    else:
        headings.append(f'<article class="frame"><h2>第 {frame["page"]} 页</h2>')
        headings.extend(f'<p>{h(row["text"])}</p>' for row in frame['rows'])
        headings.append('</article>')
    if frame['edition'] is None:
        headings.append('<p>待装载</p>')
    else:
        release_id = frame['edition']['release_id']
        column = '原文' if frame['column'] == 'original' else '译文'
        options = ''.join(f'<option value="{page}">第 {page} 页</option>' for page in view['available_pages'])
        headings.append(
            f'<p>发行 {release_id} · {column}</p><form action="/display" method="post">'
            f'<input type="hidden" name="release_id" value="{release_id}">'
            '<label>操作号<input name="operation_id" required></label>'
            f'<label>目标画面<select name="page"><option value="">黑屏</option>{options}</select></label>'
            '<button>出画</button></form>'
        )
    return ''.join(headings)


def guard_note(store):
    with store.read() as connection:
        guard = read_guard(connection)
    if guard is None:
        return ''
    params = guard['params']
    return f'<p>接力保护中 · 单号 {h(guard["relay_id"])} · 目标第 {params["target_page"]} 页</p>'


def handle_screen_request(method, path, data, api, store):
    if method == 'GET' and path in ('/', '/frame'):
        view = read_frame(store)
        if api:
            return 200, view
        return 200, render_screen(view) + guard_note(store) + LOAD_FORM
    if method == 'POST' and path == '/load':
        view = load_screen(store, form_json(data, 'bundle'), data.get('column'))
        return 200, view if api else render_screen(view) + LOAD_FORM
    if method == 'POST' and path == '/display':
        if 'page' not in data:
            raise Problem(422, '请指定目标页或黑屏')
        page = data['page']
        if not api and page == '':
            page = None
        receipt = apply_display(store, data.get('operation_id'), data.get('release_id'), page)
        if api:
            return 200, receipt
        receipt_link = link('/receipt', '本次原首执', operation_id=receipt['operation_id'])
        return 200, render_screen(read_frame(store)) + f'<p>{receipt_link}</p>' + LOAD_FORM
    if method == 'GET' and path == '/receipt':
        receipt = get_receipt(store, data.get('operation_id'))
        return 200, receipt if api else '<h1>原首执</h1>' + pretty(receipt)
    if method == 'GET' and path == '/sequence':
        sequence = current_sequence(store)
        return 200, sequence if api else '<h1>实显序号</h1>' + pretty(sequence)
    if method == 'GET' and path == '/receipts':
        receipts = read_receipts(store, data.get('after'), data.get('through'))
        return 200, receipts if api else '<h1>实显流水</h1>' + pretty(receipts)
    if method == 'POST' and path == '/guard':
        view = acquire_guard(store, data)
        return 200, view if api else '<h1>接力保护已登记</h1>' + pretty(view)
    if method == 'POST' and path == '/guard/release':
        view = release_guard(store, data.get('relay_id'))
        return 200, view if api else '<h1>接力保护已归还</h1>' + pretty(view)
    raise Problem(404, '屏端无此入口')


def serve_screen(path, screen_id, address=('127.0.0.1', 0)):
    store = ScreenStore(path, screen_id)

    def dispatch(method, route, data, api):
        return handle_screen_request(method, route, data, api, store)

    return create_server(address, f'河岸社区影展 · 屏 {store.screen_id}', dispatch)
