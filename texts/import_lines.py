from dataclasses import asdict

from festival_http import Problem
from texts.sources import capture_line_source


def normalize_lines(rows):
    if not isinstance(rows, list) or not rows:
        raise Problem(422, '讲词至少须有一行')
    seen = set()
    normalized = []
    for row in rows:
        if not isinstance(row, dict):
            raise Problem(422, '每条讲词须为对象')
        line = row.get('line')
        if type(line) is not int or line < 1 or line in seen:
            raise Problem(422, '原行号须为唯一的正整数')
        original = row.get('original')
        if not isinstance(original, str) or not original.strip():
            raise Problem(422, f'第 {line} 行须填写原文')
        translation = row.get('translation')
        if translation is not None:
            if not isinstance(translation, str):
                raise Problem(422, f'第 {line} 行的译文须为文字或空值')
            if not translation.strip():
                translation = None
        source = capture_line_source(row.get('source'), line)
        normalized.append({
            'line': line, 'original': original, 'translation': translation,
            'source': asdict(source),
        })
        seen.add(line)
    return normalized
