from festival_http import Problem, create_server, h, link
from proofs.workbench import create_proof, get_proof, initialize_proofs
from releases.archive import ReleaseArchive
from releases.routes import handle_release
from texts.archive import RevisionArchive
from texts.routes import handle_revision


EDITORIAL_HOME = '''
<h1>编辑工作台</h1>
<section><h2>录入双语讲词</h2>
<form action="/revision" method="post">
<label>稿件号<input name="manuscript" required></label>
<label>讲词行 JSON<textarea name="rows" rows="8" required></textarea></label>
<button>登记修订</button></form>
<form action="/revision" method="get">
<label>已有修订号<input name="revision_id" type="number" min="1" required></label>
<button>查看修订</button></form></section>
<section><h2>生成校样</h2><form action="/proof" method="post">
<label>修订号<input name="revision_id" type="number" min="1" required></label>
<label>旧校样号（可选）<input name="base_proof_id" type="number" min="1"></label>
<button>出样</button></form>
<form action="/proof" method="get">
<label>已有校样号<input name="proof_id" type="number" min="1" required></label>
<button>查看校样</button></form></section>
<section><h2>发行原件</h2><form action="/release" method="get">
<label>发行号<input name="release_id" type="number" min="1" required></label>
<button>领原件</button></form></section>
'''


def render_proof(proof):
    proof_id = proof['proof_id']
    fragments = [
        f'<h1>校样 {proof_id}</h1>',
        f'<p>稿件 {h(proof["manuscript"])} · 修订 {proof["revision_id"]}</p>',
    ]
    for page in proof['pages']:
        fragments.append(
            f'<section><h2>第 {page["number"]} 页</h2><table>'
            '<thead><tr><th>原行</th><th>原文</th><th>译文</th><th>出处</th></tr></thead><tbody>'
        )
        for row in page['rows']:
            translation = h(row['translation']) if row['translation'] is not None else '<strong>缺译</strong>'
            source = row['source']
            fragments.append(
                f'<tr><td>{row["line"]}</td><td>{h(row["original"])}</td>'
                f'<td>{translation}</td><td>{h(source["document"])} · {h(source["locator"])}</td></tr>'
            )
        fragments.append('</tbody></table></section>')
    if 'comparison' in proof:
        comparison = proof['comparison']
        labels = {'added': '新增', 'removed': '移除', 'changed': '有变化'}
        fragments.append(f'<section><h2>比对校样 {comparison["base_proof_id"]}</h2>')
        changes = comparison['changes']
        if changes:
            fragments.append('<ul>')
            for change in changes:
                lines = '、'.join(map(str, change['lines']))
                fragments.append(f'<li>第 {change["page"]} 页 {labels[change["kind"]]} · 原行 {lines}</li>')
            fragments.append('</ul>')
        else:
            fragments.append('<p>各页一致</p>')
        fragments.append('</section>')
    if any(page['missing'] for page in proof['pages']):
        fragments.append('<p>补齐标出的译文后，重新登记修订并出样。</p>')
    else:
        fragments.append(
            '<form action="/release" method="post">'
            f'<input type="hidden" name="proof_id" value="{proof_id}">'
            '<button>签发所审校样</button></form>'
        )
    return ''.join(fragments)


def handle_proof(method, data, api, path, revisions):
    if method == 'POST':
        proof = create_proof(path, revisions, data.get('revision_id'), data.get('base_proof_id'))
        status = 201
    elif method == 'GET':
        proof = get_proof(path, data.get('proof_id'))
        status = 200
    else:
        raise Problem(405, '该方法不能办理校样')
    if api:
        return status, proof
    return status, render_proof(proof) + f'<p>{link("/api/proof", "校样 JSON", proof_id=proof["proof_id"])}</p>'


def serve_editorial(path, address=('127.0.0.1', 0)):
    revisions = RevisionArchive(path)
    initialize_proofs(path)
    releases = ReleaseArchive(path)

    def dispatch(method, route, data, api):
        if route == '/' and method == 'GET' and not api:
            return 200, EDITORIAL_HOME
        if route == '/revision':
            return handle_revision(method, data, api, revisions)
        if route == '/proof':
            return handle_proof(method, data, api, path, revisions)
        if route == '/release':
            return handle_release(method, data, api, path, releases)
        raise Problem(404, '编辑台无此入口')

    return create_server(address, '河岸社区影展 · 编辑', dispatch)
