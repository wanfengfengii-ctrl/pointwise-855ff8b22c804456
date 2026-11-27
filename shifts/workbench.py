from festival_http import Problem, create_server, h, link, pretty
from shifts.archive import ShiftArchive
from shifts.opening import open_shift
from shifts.seal import close_shift, get_handover


def _home(clients):
    options = ''.join(f'<option value="{h(screen)}">{h(screen)}</option>' for screen in clients)
    return (
        '<h1>值班工作台</h1><section><h2>登记开场</h2><form action="/open" method="post">'
        '<label>展次号<input name="shift_id" required></label>'
        f'<label>主屏<select name="primary">{options}</select></label>'
        f'<label>侧屏<select name="secondary">{options}</select></label>'
        '<button>登记两屏起点</button></form></section>'
        '<section><h2>收场与查领</h2><form action="/close" method="post">'
        '<label>展次号<input name="shift_id" required></label><button>核录并签存</button></form>'
        '<form action="/handover" method="get">'
        '<label>展次号<input name="shift_id" required></label><button>领交班</button></form></section>'
    )


def render_handover(handover):
    shift_id = handover['shift_id']
    fragments = [f'<h1>展次 {h(shift_id)} · 交班已签存</h1>']
    for evidence in handover['screens']:
        fragments.append(
            f'<section><h2>屏 {h(evidence["screen"])}</h2>'
            f'<p>开场 {evidence["after"]} · 收场 {evidence["through"]}</p>'
        )
        if not evidence['events']:
            fragments.append('<p>屏端确认空账</p>')
        for receipt in evidence['events']:
            frame = receipt['frame']
            display = '黑屏' if frame['kind'] == 'black' else f'第 {frame["page"]} 页'
            column = '原文' if frame['column'] == 'original' else '译文'
            edition = frame['edition']
            fragments.append(
                f'<article><h3>第 {receipt["sequence"]} 笔 · {display}</h3>'
                f'<p>操作 {h(receipt["operation_id"])} · 发行 {edition["release_id"]} · '
                f'修订 {edition["revision_id"]} · {column}</p>'
            )
            if frame['rows']:
                fragments.append('<ul>')
                for row in frame['rows']:
                    source = row['source']
                    fragments.append(
                        f'<li>原行 {row["line"]} · {h(row["text"])} · '
                        f'{h(source["document"])} · {h(source["locator"])}</li>'
                    )
                fragments.append('</ul>')
            fragments.append('</article>')
        fragments.append('</section>')
    fragments.append(f'<p>{link("/api/handover", "交班 JSON", shift_id=shift_id)}</p>')
    return ''.join(fragments)


def _close_form(shift_id):
    return (
        '<form action="/close" method="post">'
        f'<input type="hidden" name="shift_id" value="{h(shift_id)}">'
        '<button>核录并签存</button></form>'
    )


def handle_shift_request(method, path, data, api, archive, clients):
    if method == 'GET' and path == '/' and not api:
        return 200, _home(clients)
    if method == 'POST' and path == '/open':
        shift = open_shift(archive, clients, data.get('shift_id'), data.get('primary'), data.get('secondary'))
        if api:
            return 200, shift
        shift_id = shift['shift_id']
        starts = ''.join(f'<li>屏 {h(screen)} · {shift["starts"][screen]}</li>' for screen in shift['screens'])
        lookup = link('/handover', '按号查领', shift_id=shift_id)
        return 200, f'<h1>展次 {h(shift_id)} · 开场记录</h1><ul>{starts}</ul><p>{lookup}</p>' + _close_form(shift_id)
    try:
        if method == 'POST' and path == '/close':
            handover = close_shift(archive, clients, data.get('shift_id'))
        elif method == 'GET' and path == '/handover':
            handover = get_handover(archive, data.get('shift_id'))
        else:
            raise Problem(404, '值班台无此入口')
    except Problem as exc:
        if api or exc.status != 409 or not exc.details:
            raise
        return 409, '<h1>交班待核</h1>' + pretty(exc.details) + _close_form(exc.details['shift_id'])
    return 200, handover if api else render_handover(handover)


def serve_shifts(path, clients, address=('127.0.0.1', 0)):
    archive = ShiftArchive(path)
    clients = dict(clients)

    def dispatch(method, route, data, api):
        return handle_shift_request(method, route, data, api, archive, clients)

    return create_server(address, '河岸社区影展 · 值班', dispatch)
