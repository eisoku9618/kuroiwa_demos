"""Report potential jumps in the exposition in reading order. Warnings need human review."""
import os
from pathlib import Path
import re
import sys

from ai import ask

ROOT = Path(__file__).resolve().parents[1]
MATH = re.compile(r'\$([^$]+)\$')
# Focus on named subscripts rather than indices such as k, i or 1.
SYMBOL = re.compile(r'(?<![a-zA-Z\\])(?:[a-zA-Z]|\\(?:eta|sigma|omega|delta|theta))_\{?(?:\\(?:alpha|beta|gamma|theta)|[a-hqv])\b')
CUE = re.compile(r'と書|と呼|と置|とお|とする|と定義|を表|と表|と略|と仮定|のとき')


def sources():
    for name in re.findall(r'\\input\{([^}]+)\}', (ROOT / 'kf.tex').read_text()):
        yield name, (ROOT / name).read_text()


def inspect(text, seen):
    """Look for an unexplained first RHS use, or a section starting with equations."""
    lead = False
    display = drawing = False
    for ln, line in enumerate(text.splitlines(), 1):
        line = re.sub(r'(?<!\\)%.*', '', line).strip()
        if not line:
            continue
        if r'\begin{tikzpicture}' in line:
            drawing = True
        if drawing:
            drawing = r'\end{tikzpicture}' not in line
            continue
        if line.startswith((r'\topic{', r'\stephead{')):
            lead = True
            continue
        if line.startswith((r'\[', r'\begin{align', r'\begin{equation')):
            if lead:
                yield ln, '見出し直後の式です。何を求めるための式か、前置きを確認してください。'
            display, lead = True, False
        if re.search(r'[ぁ-んァ-ヶ一-鿿]', MATH.sub('', line)):
            lead = False
        for expr in ([line] if display else MATH.findall(line)):
            for match in SYMBOL.finditer(expr):
                name = match[0].replace('{', '')
                # c_alpha, c_beta, ... share one trigonometric abbreviation.
                if re.fullmatch(r'[cCsS]_\\(?:alpha|beta|gamma|theta)', name):
                    name = name[0] + '_angle'
                if name in seen:
                    continue
                seen.add(name)
                if '=' in expr[:match.start()] and not CUE.search(line.split('$')[0]):
                    yield ln, f'{name} が等号の右側で初登場します。既出の量との関係を先に説明しましたか。'
        if line.startswith((r'\]', r'\end{align', r'\end{equation')):
            display = False


def ai_findings(key, files):
    prompt = """日本語の技術教材を初めて読む人の立場で、ファイルを入力順に通読する。
Google Technical Writing の progressive disclosure に照らし、具体例から一般式へ進む前に
目的や前提が明確か、用語や記号を使う前に意味が分かるか、章をまたいだ仮定の変更、
新しい雑音源や座標系への切り替え、途中式の省略を点検する。例えば、まとめた誤差を
分解するなら既出の量との関係が説明されたか。単なる新記号や説明済みの箇所を指摘しない。
重要なものを最大8件。該当しなければ空配列。file と line は入力のファイル名と行番号、
comment に既出の説明、飛躍の理由、具体的な補足案を日本語で書く。"""
    props = {'file': {'type': 'string', 'enum': list(files)}, 'line': {'type': 'integer'},
             'comment': {'type': 'string'}}
    schema = {'findings': {'type': 'array', 'items': {'type': 'object', 'properties': props,
              'required': list(props), 'additionalProperties': False}}}
    numbered = {f: '\n'.join(f'{n} {s}' for n, s in enumerate(t.splitlines(), 1))
                for f, t in files.items()}
    for item in ask(key, prompt, numbered, schema)['findings']:
        if 1 <= item['line'] <= len(files[item['file']].splitlines()):
            yield item['file'], item['line'], item['comment']


def main(target):
    files, seen = dict(sources()), set()
    notes = [(f, n, msg) for f, t in files.items() for n, msg in inspect(t, seen)]
    status = 'AI 未実行（PR・作業ブランチまたはキー未設定）。規則による検査のみ。'
    key = os.environ.pop('KALMAN_OPENAI_API_KEY', None)
    if key:
        try:
            notes.extend(list(ai_findings(key, files)))
            status = '規則と AI による検査を実行。'
        except Exception as exc:
            status = f'AI 検査失敗 ({type(exc).__name__})。規則による検査のみ。'
            print('::warning::' + status)
    lines = ['段階的な説明と記号の導入', status, f'要確認 {len(notes)} 件。自動判定には見落としや誤検出があります。']
    for path, n, comment in notes:
        lines.append(f'{path}:{n}  {comment}')
        safe = comment.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print(f'::warning file=tex/KalmanFilter/{path},line={n}::{safe}')
    target.write_text('\n\n'.join(lines) + '\n')
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as fp:
            print(f'### 原稿チェック\n{status}\n\n要確認 {len(notes)} 件。詳細は kalman-review を参照。', file=fp)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
