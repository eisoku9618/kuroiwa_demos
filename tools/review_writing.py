"""Offline review of technical articles using the contributor guide."""
import argparse
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'docs/technical-writing.md'
PURPOSE = 'Purpose before equations'
NOTATION = 'First use of notation'
TRANSITION = 'Transitions in a derivation'
INPUT = re.compile(r'^\s*\\(?:input|include)\{([^{}]+)\}')
HEADING = re.compile(r'^(?:#{1,6}\s|\\(?:topic|stephead|(?:sub)*section|chapter)\*?[\[{])')
DISPLAY = re.compile(r'^(?:\$\$|\\\[|\\begin\{(?:align|equation|gather|multline)\*?\})')
END = re.compile(r'(?:\$\$|\\\]|\\end\{(?:align|equation|gather|multline)\*?\})')
MATH = re.compile(r'\$([^$]+)\$|\\\((.+?)\\\)')
# Concentrate on named subscripts. Skip common running indices i, j, k, t and coordinate axes x, y, z.
SYMBOL = re.compile(r'(?<![a-zA-Z\\])(?:[a-zA-Z]|\\(?:eta|sigma|omega|delta|theta))_\{?(?:\\(?:alpha|beta|gamma|theta)|[a-hl-su-w])\b')
CUE = re.compile(r'と書|と呼|と置|とお|とする|と定義|を表|と表|と仮定|のとき|\b(?:let|denote|define|where)\b', re.I)


def questions(guide):
    """Use the author's actual review questions for local and CI findings."""
    items = re.findall(r'^### (.+)\n\n([^\n]+\?)$', guide, re.M)
    if len(items) != 3 or set(dict(items)) != {PURPOSE, NOTATION, TRANSITION}:
        raise ValueError('Expected three review headings with questions in docs/technical-writing.md')
    return dict(items)


def read_sources(path, root=None, active=()):
    """Expand literal inputs without executing TeX or following paths outside the checkout."""
    path = path.resolve()
    root = root or path.parent
    name = path.relative_to(ROOT).as_posix()
    if path in active:
        raise ValueError(f'Recursive input in {name}')
    lines = path.read_text(encoding='utf-8').splitlines()
    tex = path.suffix == '.tex'
    fence = None
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if fence:
            if line.startswith(fence) or (tex and fence in line):
                fence = None
            continue
        if not tex and line.startswith(('~~~', '```')):
            fence = line[:3]
            continue
        if tex:
            line = re.sub(r'(?<!\\)%.*', '', line).strip()
            block = re.search(r'\\begin\{(tikzpicture|verbatim|lstlisting|minted)\}', line)
            if block:
                end = r'\end{' + block[1] + '}'
                fence = None if end in line else end
                continue
            include = INPUT.match(line)
            if include:
                child = root / include[1]
                if not child.suffix:
                    child = child.with_suffix('.tex')
                if child.is_file() and child.suffix == '.tex':
                    yield from read_sources(child, root, active + (path,))
                    continue
        if line:
            yield name, number, line


def inspect(lines, guide):
    messages = questions(guide)
    seen = set()
    pending = None
    display = False
    for name, number, line in lines:
        if HEADING.match(line):
            pending = PURPOSE
            continue
        start = None if display else DISPLAY.match(line)
        if start:
            if pending:
                yield name, number, messages[pending]
            display = True
        if display:
            expressions = [line]
        else:
            expressions = [m[1] or m[2] for m in MATH.finditer(line)]
            prose = re.sub(r'\\[a-zA-Z]+|[{}]', '', MATH.sub('', line))
            if re.search(r'[ぁ-んァ-ヶ一-鿿a-zA-Z]', prose):
                pending = None
        for expr in expressions:
            for match in SYMBOL.finditer(expr):
                symbol = match[0].replace('{', '')
                token = re.sub(r'^([cCsS])_\\(?:alpha|beta|gamma|theta)$', r'\1_angle', symbol)
                if token in seen:
                    continue
                seen.add(token)
                if '=' in expr[:match.start()] and not CUE.search(line.split('$')[0]):
                    yield name, number, f'{symbol} — {messages[NOTATION]}'
        if display and END.search(line, start.end() if start else 0):
            display = False
            pending = TRANSITION


def articles():
    files = subprocess.check_output(['git', 'ls-files', '-z', '*.tex', '*.md'], cwd=ROOT)
    paths = [ROOT / name for name in files.decode().split('\0') if name]
    for path in paths:
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix == '.md' or r'\documentclass' in path.read_text():
            yield path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='*', type=Path)
    args = parser.parse_args()
    guide = GUIDE.read_text()
    questions(guide)
    count = 0
    for path in args.files or articles():
        print(f'Reviewing {path.resolve().relative_to(ROOT)}')
        for name, number, message in inspect(read_sources(path), guide):
            print(f'{name}:{number}  {message}')
            count += 1
    print(f'{count} possible gaps. Review manually with docs/technical-writing.md.')


if __name__ == '__main__':
    main()
