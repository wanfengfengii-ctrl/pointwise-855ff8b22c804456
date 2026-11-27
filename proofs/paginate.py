LINES_PER_PAGE = 4


def paginate_revision(revision):
    rows = revision['rows']
    pages = []
    for start in range(0, len(rows), LINES_PER_PAGE):
        page_rows = rows[start:start + LINES_PER_PAGE]
        pages.append({
            'number': len(pages) + 1,
            'rows': page_rows,
            'missing': [row['line'] for row in page_rows if row['translation'] is None],
        })
    return pages
