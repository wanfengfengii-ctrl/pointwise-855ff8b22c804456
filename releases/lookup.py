from festival_http import Problem, number


def get_release(archive, release_id):
    release_id = number(release_id, '发行号')
    bundle = archive.get(release_id)
    if bundle is None:
        raise Problem(404, f'没有发行 {release_id}')
    return bundle
