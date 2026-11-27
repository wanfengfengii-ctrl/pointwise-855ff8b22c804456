from hashlib import sha256

from festival_http import Problem, encode, name, number
from proofs.paginate import LINES_PER_PAGE
from texts.import_lines import normalize_lines


COLUMNS = ('original', 'translation')
IDENTITY_FIELDS = ('release_id', 'proof_id', 'revision_id', 'manuscript')


def fingerprint(value):
    return sha256(encode(value).encode('utf-8')).hexdigest()


def build_bundle(proof, release_id):
    bundle = {
        'release_id': release_id, 'proof_id': proof['proof_id'],
        'revision_id': proof['revision_id'], 'manuscript': proof['manuscript'],
        'pages': proof['pages'],
    }
    return {**bundle, 'digest': fingerprint(bundle)}


def validate_identity(identity):
    if not isinstance(identity, dict) or set(identity) != {*IDENTITY_FIELDS, 'digest'}:
        raise Problem(422, '发行出处字段不完整')
    for field in IDENTITY_FIELDS[:-1]:
        if type(identity[field]) is not int:
            raise Problem(422, '发行出处编号无效')
        number(identity[field], field)
    name(identity['manuscript'], '稿件号')
    digest = identity['digest']
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise Problem(422, '发行原件摘要无效')


def bundle_identity(bundle):
    return {field: bundle[field] for field in (*IDENTITY_FIELDS, 'digest')}


def validate_bundle(bundle):
    if not isinstance(bundle, dict) or set(bundle) != {*IDENTITY_FIELDS, 'pages', 'digest'}:
        raise Problem(422, '发行原件字段不完整')
    validate_identity(bundle_identity(bundle))
    pages = bundle['pages']
    if not isinstance(pages, list) or not pages:
        raise Problem(422, '发行原件须包含页对')
    all_rows = []
    for index, page in enumerate(pages, 1):
        if (not isinstance(page, dict) or set(page) != {'number', 'rows', 'missing'}
                or type(page['number']) is not int or page['number'] != index or page['missing'] != []):
            raise Problem(422, f'第 {index} 页页序或缺译标记无效')
        rows = page['rows']
        if not isinstance(rows, list) or not 1 <= len(rows) <= LINES_PER_PAGE:
            raise Problem(422, f'第 {index} 页须有一至四对讲词')
        if index < len(pages) and len(rows) != LINES_PER_PAGE:
            raise Problem(422, f'第 {index} 页尚未排满')
        all_rows.extend(rows)
    normalized = normalize_lines(all_rows)
    if normalized != all_rows or any(row['translation'] is None for row in normalized):
        raise Problem(422, '发行页对无法核对行位、文字或出处')
    original = {key: value for key, value in bundle.items() if key != 'digest'}
    if fingerprint(original) != bundle['digest']:
        raise Problem(422, '发行原件与其摘要不符')
    return bundle


def select_column(bundle, column):
    if column not in COLUMNS:
        raise Problem(422, '屏端栏位须为原文或译文')
    edition = bundle_identity(validate_bundle(bundle))
    pages = []
    for page in bundle['pages']:
        frame = {
            'kind': 'page', 'edition': edition, 'column': column, 'page': page['number'],
            'rows': [
                {'line': row['line'], 'text': row[column], 'source': row['source']}
                for row in page['rows']
            ],
        }
        pages.append({**frame, 'page_digest': fingerprint(frame)})
    return {'edition': edition, 'column': column, 'pages': pages}
