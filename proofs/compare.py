def _positions(page):
    if page is None:
        return {}
    return {row['line']: (position, row) for position, row in enumerate(page['rows'])}


def compare_proofs(before, after):
    old_pages = {page['number']: page for page in before['pages']}
    new_pages = {page['number']: page for page in after['pages']}
    changes = []
    for number in sorted(old_pages.keys() | new_pages.keys()):
        old = old_pages.get(number)
        new = new_pages.get(number)
        old_rows = _positions(old)
        new_rows = _positions(new)
        line_order = dict.fromkeys([*new_rows, *old_rows])
        changed = [line for line in line_order if old_rows.get(line) != new_rows.get(line)]
        if changed:
            kind = 'added' if old is None else 'removed' if new is None else 'changed'
            changes.append({'page': number, 'kind': kind, 'lines': changed})
    return changes
