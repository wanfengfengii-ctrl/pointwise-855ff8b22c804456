from festival_http import Problem, form_json, h, link
from texts.revisions import get_revision, register_revision


def handle_revision(method, data, api, archive):
    if method == 'POST':
        revision = register_revision(archive, data.get('manuscript'), form_json(data, 'rows'))
        status = 201
    elif method == 'GET':
        revision = get_revision(archive, data.get('revision_id'))
        status = 200
    else:
        raise Problem(405, '该方法不能办理修订')
    if api:
        return status, revision
    body = ''.join(
        f'<tr><td>{row["line"]}</td><td>{h(row["original"])}</td>'
        f'<td>{h(row["translation"] if row["translation"] is not None else "缺译")}</td>'
        f'<td>{h(row["source"]["document"])} · {h(row["source"]["locator"])}</td></tr>'
        for row in revision['rows']
    )
    revision_id = revision['revision_id']
    content = (
        f'<h1>修订 {revision_id}</h1><p>稿件 {h(revision["manuscript"])}，共 {revision["row_count"]} 行</p>'
        '<table><thead><tr><th>原行</th><th>原文</th><th>译文</th><th>出处</th></tr></thead>'
        f'<tbody>{body}</tbody></table>'
        '<form method="post" action="/proof">'
        f'<input type="hidden" name="revision_id" value="{revision_id}">'
        '<label>旧校样号（可选）<input name="base_proof_id" type="number" min="1"></label>'
        '<button>生成校样</button></form>'
        f'<p>{link("/api/revision", "修订 JSON", revision_id=revision_id)}</p>'
    )
    return status, content
