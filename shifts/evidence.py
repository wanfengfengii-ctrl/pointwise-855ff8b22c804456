from festival_http import Problem, name, number
from proofs.paginate import LINES_PER_PAGE
from releases.bundles import COLUMNS, fingerprint, validate_identity
from texts.sources import capture_line_source


def _verify_frame(frame):
    if not isinstance(frame, dict):
        raise ValueError('缺少实际画面')
    try:
        validate_identity(frame.get('edition'))
    except Problem as exc:
        raise ValueError('发行出处无效') from exc
    if frame.get('column') not in COLUMNS:
        raise ValueError('缺少装载栏位')
    kind = frame.get('kind')
    rows = frame.get('rows')
    if kind == 'black':
        if 'page' not in frame or frame['page'] is not None or rows != []:
            raise ValueError('黑屏首执带有页内容')
        return
    if kind != 'page' or type(frame.get('page')) is not int or frame['page'] < 1:
        raise ValueError('实显页号无效')
    if not isinstance(rows, list) or not 1 <= len(rows) <= LINES_PER_PAGE:
        raise ValueError('实显页缺少行内容')
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('实显行无效')
        line = row.get('line')
        text = row.get('text')
        if type(line) is not int or line < 1 or line in seen or not isinstance(text, str) or not text.strip():
            raise ValueError('实显行号或文字无效')
        try:
            capture_line_source(row.get('source'), line)
        except Problem as exc:
            raise ValueError('实显行出处无效') from exc
        seen.add(line)
    projection = {key: value for key, value in frame.items() if key != 'page_digest'}
    if fingerprint(projection) != frame.get('page_digest'):
        raise ValueError('实显页与其原装载出处不符')


def verify_screen_evidence(screen, after, through, receipts):
    try:
        number(after, '开场序号', minimum=0)
        number(through, '收场序号', minimum=0)
    except Problem as exc:
        raise ValueError('核录边界无效') from exc
    if type(after) is not int or type(through) is not int or after > through:
        raise ValueError('核录边界无效')
    if not isinstance(receipts, list) or len(receipts) != through - after:
        raise ValueError('原生序列不完整')
    operations = set()
    for sequence, receipt in enumerate(receipts, after + 1):
        if (not isinstance(receipt, dict) or receipt.get('screen') != screen
                or type(receipt.get('sequence')) is not int or receipt['sequence'] != sequence):
            raise ValueError('首执的所属屏或原生序号不符')
        try:
            operation = name(receipt.get('operation_id'), '操作号')
        except Problem as exc:
            raise ValueError('原操作号无效') from exc
        if operation in operations:
            raise ValueError('同一操作号重复出现')
        operations.add(operation)
        _verify_frame(receipt.get('frame'))
    return {'screen': screen, 'after': after, 'through': through, 'events': receipts}
