from dataclasses import dataclass

from festival_http import Problem


@dataclass(frozen=True)
class LineSource:
    document: str
    locator: str


def capture_line_source(value, line):
    if not isinstance(value, dict):
        raise Problem(422, f'第 {line} 行须填写出处')
    document = value.get('document')
    locator = value.get('locator')
    if any(not isinstance(text, str) or not text.strip() for text in (document, locator)):
        raise Problem(422, f'第 {line} 行的出处须包含文档及位置')
    return LineSource(document, locator)
