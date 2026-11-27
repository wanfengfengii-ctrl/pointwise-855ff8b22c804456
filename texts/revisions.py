from festival_http import Problem, name, number
from texts.import_lines import normalize_lines


def register_revision(archive, manuscript, rows):
    manuscript = name(manuscript, '稿件号')
    return archive.append(manuscript, normalize_lines(rows))


def get_revision(archive, revision_id):
    revision_id = number(revision_id, '修订号')
    revision = archive.get(revision_id)
    if revision is None:
        raise Problem(404, f'没有修订 {revision_id}')
    return revision
