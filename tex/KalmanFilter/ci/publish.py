"""Build the reading edition from kf.tex and its compiled equation numbers."""
from copy import deepcopy
import os
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from lxml import etree, html

ROOT = Path(__file__).resolve().parents[1]


def run(*cmd, **kwargs):
    return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE, **kwargs).stdout


def diagrams(preamble, pictures, out):
    """Use the same fonts, macros and drawing commands as the Japanese PDF."""
    with tempfile.TemporaryDirectory() as tmp:
        src = (preamble + r"""
\usepackage[active,tightpage,xetex]{preview}
\PreviewEnvironment{tikzpicture}
\begin{document}
""" + '\n'.join(pictures) + r'\end{document}')
        Path(tmp, 'fig.tex').write_text(src)
        run('xelatex', '-no-shell-escape', '-halt-on-error', 'fig.tex', cwd=tmp)
        for i in range(1, len(pictures) + 1):
            run('pdftocairo', '-svg', '-f', str(i), '-l', str(i),
                str(Path(tmp, 'fig.pdf')), str(out / f'fig{i}.svg'))


def read_tex(out):
    main = (ROOT / 'kf.tex').read_text()
    preamble, document = main.split(r'\begin{document}')
    tex = '\n'.join((ROOT / p).read_text()
                    for p in re.findall(r'\\input\{([^}]+)\}', document))
    numbers = dict(re.findall(r'\\newlabel\{(eq:[^}]+)\}\{\{(\d+)\}',
                              (ROOT / '.tmp/kf.aux').read_text()))
    pics = []

    def figure(m):
        pics.append(m[0])
        return '\n\n' + r'\includegraphics{fig%d.svg}' % len(pics) + '\n\n'

    tex = re.sub(r'\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}', figure, tex, flags=re.S)
    diagrams(preamble, pics, out)
    # Move the optional introductory note before the topic heading.
    tex = re.sub(r'\\topic\[(.*?)^\]\s*\{([^{}]+)\}\n', r'\1\n\n\\topic{\2}\n', tex, flags=re.S | re.M)
    tex = re.sub(r'\\begin\{minipage\}(?:\[t\])?\{[^}]+\}|\\end\{minipage\}|\\hfill',
                 '\n\n', tex)
    tex = tex.replace(r'\centering', '').replace(r'\hrule', '')
    tex = re.sub(r'\\pdfbookmark.*\n', '', tex)
    tex = re.sub(r'\{\\sffamily\\bfseries\\huge (.*?)\\par\}', r'\\section{\1}', tex)
    tex = re.sub(r'\\begin\{tabular\*\}.*?(lc+).*', r'\\begin{tabular}{\1}', tex)
    tex = tex.replace(r'\end{tabular*}', r'\end{tabular}')
    tex = re.sub(r'\\eqref\{([^}]+)\}', lambda m: r'\href{#%s}{(%s)}' %
                 (m[1], numbers[m[1]]), tex)
    tex = re.sub(r'\\guide\{([^}]+)\}\{([^}]+)\}', r'\\par\\href{#\1}{\2}\\par', tex)
    # Preserve the numbering of individual rows in a numbered align environment.
    tex = re.sub(r'\\begin\{align\}(.*?)\\end\{align\}',
                 lambda m: '\n'.join(r'\[\begin{aligned}' + row + r'\end{aligned}\]'
                                      for row in m[1].split(r'\\')), tex, flags=re.S)
    macros = '\n'.join(re.findall(r'^\\(?:newcommand|DeclareMathOperator)\{\\(?:T|dd|rot|om|ez|atan|diag|cov)\}.*', preamble, re.M))
    src = macros + r"""
\newcommand{\partmark}[1]{\subsection{#1}}
\newcommand{\topic}[1]{\subsubsection{#1}}
\newcommand{\stephead}[1]{\paragraph{#1}}
\newcommand{\note}[2]{\begin{quote}\textbf{#1}\quad #2\end{quote}}

""" + tex
    body = run('pandoc', '-f', 'latex', '-t', 'html5', '--mathjax', '--wrap=none', input=src)
    root = html.fragment_fromstring(body, create_parent='main')
    if len(root.findall('.//h3')) != tex.count(r'\topic{'):
        raise ValueError('Topic lost in conversion')
    for n, heading in enumerate(root.iter('h3'), 1):
        heading.set('data-number', f'{n:02}')
    for img, pic in zip(root.iter('img'), pics, strict=True):
        img.set('alt', img.xpath('preceding::*[self::h1 or self::h3 or self::h4][1]')[0].text_content())
        # Keep the source drawing intact and provide a legend for its Japanese labels.
        labels = re.findall(r'[ぁ-ヿ一-鿿]+(?: \$2\$ [ぁ-ヿ一-鿿]+)?', pic)
        if labels:
            img.set('data-labels', '|'.join(dict.fromkeys(labels)).replace('$', ''))
    for elem in root.xpath('//*[@style]'):
        style = elem.get('style')
        if 'rust!' in style:
            elem.set('class', 'contrast')
        if 'color:' in style:
            del elem.attrib['style']
    return root, numbers


def render_math(root, numbers):
    """Render once, with no browser script or external font service."""
    formulas = root.xpath('//span[starts-with(@class, "math ")]')
    expressions = []
    for span in formulas:
        expr = span.text[2:-2]
        labels = re.findall(r'\\label\{([^}]+)\}', expr)
        for label in labels:
            etree.SubElement(span, 'a', id=label)
        if labels:
            tag = ', '.join(numbers[label] for label in labels)
            expr = re.sub(r'\\label\{[^}]+\}', '', expr) + r'\tag{' + tag + '}'
        expressions.append([expr, 'display' in span.get('class')])
    js = r"""
    const katex = require('katex');
    const expressions = JSON.parse(require('fs').readFileSync(0, 'utf8'));
    process.stdout.write(JSON.stringify(expressions.map(([s, displayMode]) =>
      katex.renderToString(s, {displayMode, strict:'ignore', throwOnError:true}))));
    """
    rendered = run('node', '-e', js, input=json.dumps(expressions))
    for span, markup in zip(formulas, json.loads(rendered), strict=True):
        span.text = None
        span.append(html.fragment_fromstring(markup))


def write_site(out, key=None):
    from translate import translate
    out.mkdir(parents=True, exist_ok=True)
    root, numbers = read_tex(out)
    shutil.copyfile(ROOT / 'kf.pdf', out / 'kf.pdf')
    dist = Path(run('node', '-p', "require.resolve('katex')").strip()).parent
    shutil.copy(dist / 'katex.min.css', out)
    shutil.copy(dist.parent / 'LICENSE', out / 'KaTeX-LICENSE.txt')
    shutil.copytree(dist / 'fonts', out / 'fonts', dirs_exist_ok=True)
    shutil.copy(Path(__file__).with_name('reading.css'), out)
    editions = {'ja': ('日本語', 'index.html', 'kf.pdf')}
    if key:
        editions.update({'en': ('English', 'en.html', 'kf-en.pdf'),
                         'zh-Hans': ('简体中文', 'zh-Hans.html', 'kf-zh-Hans.pdf')})
    for lang, (name, filename, pdf) in editions.items():
        article = deepcopy(root)
        if lang != 'ja':
            translate(article, lang, key)
        render_math(article, numbers)
        page = html.Element('html', lang=lang)
        head = etree.SubElement(page, 'head')
        etree.SubElement(head, 'meta', charset='utf-8')
        etree.SubElement(head, 'meta', name='viewport', content='width=device-width, initial-scale=1')
        etree.SubElement(head, 'title').text = article.find('h1').text
        for css in ['katex.min.css', 'reading.css']:
            etree.SubElement(head, 'link', rel='stylesheet', href=css)
        body = etree.SubElement(page, 'body')
        nav = etree.SubElement(body, 'nav')
        etree.SubElement(nav, 'b').text = 'IMU  /  Eisoku Kuroiwa'
        for code, (caption, url, _) in editions.items():
            etree.SubElement(nav, 'a', href=url, hreflang=code).text = caption
        etree.SubElement(nav, 'a', href=pdf).text = 'PDF ↓'
        if lang != 'ja':
            etree.SubElement(body, 'small').text = 'AI · ' + name
        body.append(article)
        ids = set(page.xpath('//@id'))
        for ref in page.xpath('//a/@href'):
            if ref.startswith('#') and ref[1:] not in ids:
                raise ValueError('Broken anchor ' + ref)
        if not numbers.keys() <= ids:
            raise ValueError('Missing equation or topic')
        (out / filename).write_bytes(html.tostring(page, encoding='utf-8', doctype='<!doctype html>'))
    return editions


def verify_and_print(out, editions):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        chrome = shutil.which('google-chrome') or shutil.which('chromium')
        browser = pw.chromium.launch(executable_path=chrome)
        for lang, (_, filename, pdf) in editions.items():
            page = browser.new_page(viewport={'width': 390, 'height': 840})
            # Intercept every request and serve only the generated assets.
            def serve(route):
                path = (out / route.request.url.removeprefix('http://localhost/')).resolve()
                if path.is_relative_to(out) and path.is_file():
                    route.fulfill(path=path)
                else:
                    route.abort()
            page.route('**/*', serve)
            page.goto('http://localhost/' + filename)
            page.evaluate('document.fonts.ready')
            if not page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                && [...document.images].every(i => i.naturalWidth > 0)
                && !document.querySelector('.katex-error')"""):
                raise ValueError(f'{lang}: missing image, broken formula or mobile overflow')
            if lang != 'ja':
                page.emulate_media(media='print')
                page.set_viewport_size({'width': 680, 'height': 1000})
                page.evaluate("""() => {
                    for (const el of document.querySelectorAll('.math.display, table')) {
                        if (el.scrollWidth > el.clientWidth)
                            el.style.zoom = 0.98 * el.clientWidth / el.scrollWidth;
                    }
                }""")
                page.pdf(path=str(out / pdf), prefer_css_page_size=True, print_background=True)
            page.close()
        browser.close()


if __name__ == '__main__':
    # Never forward the API key to TeX, Pandoc, Node or the browser.
    key = os.environ.pop('KALMAN_OPENAI_API_KEY', None)
    dest = Path(sys.argv[1]).resolve()
    try:
        editions = write_site(dest, key)
    except Exception as error:
        if not key:
            raise
        print(f'::warning::Translation failed ({type(error).__name__}). Publishing Japanese only.')
        for name in ('en.html', 'zh-Hans.html'):
            (dest / name).unlink(missing_ok=True)
        editions = write_site(dest)
    verify_and_print(dest, editions)
