from festival_http import Problem, create_server, h, link, pretty
from shifts.archive import ShiftArchive
from shifts.opening import open_shift
from shifts.relay import get_relay, preview_start, submit_relay
from shifts.relay_archive import RelayArchive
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
        '<section><h2>双屏接力翻页</h2><form action="/relay/preview" method="get">'
        f'<label>主屏<select name="primary">{options}</select></label>'
        f'<label>侧屏<select name="secondary">{options}</select></label>'
        '<button>查看接力起点</button></form>'
        '<form action="/relay" method="get">'
        '<label>接力单号<input name="relay_id" required></label><button>按号查单</button></form></section>'
    )


def render_relay_preview(preview):
    hidden = ''.join(
        f'<input type="hidden" name="{key}" value="{h(preview[key])}">'
        for key in ('primary', 'secondary', 'release_id', 'release_digest',
                    'old_page', 'primary_sequence', 'secondary_sequence')
    )
    targets = ''.join(
        f'<option value="{page}">第 {page} 页</option>'
        for page in preview['available_pages'] if page != preview['old_page']
    )
    return (
        '<h1>接力起点</h1>'
        f'<p>发行 {preview["release_id"]} · 摘要 {h(preview["release_digest"])}</p>'
        f'<p>主屏 {h(preview["primary"])}（原文）· 实显序号 {preview["primary_sequence"]} · '
        f'侧屏 {h(preview["secondary"])}（译文）· 实显序号 {preview["secondary_sequence"]}</p>'
        f'<p>两屏同亮第 {preview["old_page"]} 页</p>'
        '<section><h2>申请接力翻页</h2><form action="/relay" method="post">'
        f'{hidden}'
        '<label>接力单号<input name="relay_id" required></label>'
        f'<label>目标页<select name="target_page">{targets}</select></label>'
        '<label>先暂黑屏<select name="first">'
        '<option value="secondary">侧屏先暂黑</option>'
        '<option value="primary">主屏先暂黑</option>'
        '</select></label>'
        '<button>申请接力翻页</button></form></section>'
    )


def render_relay_order(order):
    request = order['request']
    labels = {'pending': '待核', 'completed': '已办结', 'rejected': '已拒办'}
    first = '主屏先暂黑' if request.get('first') == 'primary' else '侧屏先暂黑'
    fragments = [
        f'<h1>接力单 {h(order["relay_id"])} · {labels[order["status"]]}</h1>',
        f'<p>主屏 {h(request["primary"])} · 侧屏 {h(request["secondary"])} · '
        f'发行 {request["release_id"]} · 第 {request["old_page"]} 页 → 第 {request["target_page"]} 页 · {first}</p>'
        f'<p>起点序号 · 主屏 {request["primary_sequence"]} · 侧屏 {request["secondary_sequence"]}</p>',
    ]
    if order['reason']:
        fragments.append(f'<p>说明：{h(order["reason"])}</p>')
    if order['steps']:
        fragments.append('<section><h2>已核实实显步骤</h2>')
        for receipt in order['steps']:
            frame = receipt['frame']
            display = '黑屏' if frame['kind'] == 'black' else f'第 {frame["page"]} 页'
            fragments.append(
                f'<article><h3>屏 {h(receipt["screen"])} · 第 {receipt["sequence"]} 笔 · {display}</h3>'
                f'<p>操作 {h(receipt["operation_id"])}</p>'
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
    if order['status'] == 'pending':
        fields = ''.join(
            f'<input type="hidden" name="{h(key)}" value="{h(value)}">'
            for key, value in request.items()
        )
        fragments.append(
            f'<section><h2>续办</h2><form action="/relay" method="post">{fields}'
            '<button>按原参数续办</button></form></section>'
        )
    fragments.append(f'<p>{link("/api/relay", "接力单 JSON", relay_id=order["relay_id"])}</p>')
    return ''.join(fragments)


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


def handle_shift_request(method, path, data, api, archive, clients, relays):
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
    if method == 'GET' and path == '/relay/preview':
        preview = preview_start(clients, data.get('primary'), data.get('secondary'))
        return 200, preview if api else render_relay_preview(preview)
    if method == 'POST' and path == '/relay':
        status, order = submit_relay(relays, clients, data)
        return status, order if api else render_relay_order(order)
    if method == 'GET' and path == '/relay':
        order = get_relay(relays, data.get('relay_id'))
        return 200, order if api else render_relay_order(order)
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
    relays = RelayArchive(path)
    clients = dict(clients)

    def dispatch(method, route, data, api):
        return handle_shift_request(method, route, data, api, archive, clients, relays)

    return create_server(address, '河岸社区影展 · 值班', dispatch)
