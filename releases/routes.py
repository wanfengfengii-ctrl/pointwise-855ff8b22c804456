from festival_http import Problem, link, pretty
from releases.approve import approve_release
from releases.lookup import get_release


def handle_release(method, data, api, path, archive):
    if method == 'POST':
        bundle = approve_release(path, archive, data.get('proof_id'))
        status = 201
    elif method == 'GET':
        bundle = get_release(archive, data.get('release_id'))
        status = 200
    else:
        raise Problem(405, '该方法不能办理发行')
    if api:
        return status, bundle
    release_id = bundle['release_id']
    return status, (
        f'<h1>发行 {release_id}</h1>'
        f'<p>{link("/proof", "所审校样", proof_id=bundle["proof_id"])} · '
        f'{link("/api/release", "冻结原件 JSON", release_id=release_id)}</p>'
        + pretty(bundle)
    )
