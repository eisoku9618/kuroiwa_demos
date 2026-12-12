"""Build a self-contained HTML reading edition and a PDF from a LaTeX entry point."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from lxml import etree, html

HERE = Path(__file__).resolve().parent
LATEXRUN = HERE.parents[1] / 'tex/3rdparty/latexrun'


def run(*cmd, **kwargs):
    return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE, **kwargs).stdout


def compile_pdf(source, build, out):
    """Keep auxiliary files and the working PDF out of the article directory."""
    # Use the final pass in the build directory. A separate latexrun copy can
    # contain the first pass, before cross-references and bookmarks resolve.
    pdf = source.with_suffix('.pdf').name
    subprocess.run([LATEXRUN, '--latex-cmd=xelatex', '--latex-args=-no-shell-escape',
                    '--bibtex-cmd=pbibtex', '-O', build.name, '-o', build.name + '/' + pdf,
                    source.name], cwd=source.parent, check=True, env={**os.environ, 'TEXINPUTS': 'styles:'})
    log = (build / (source.stem + '.log')).read_text(errors='replace')
    errors = [line for line in log.splitlines()
              if re.search('Overfull|Missing character|undefined references|multiply defined', line)]
    if errors:
        raise ValueError('\n'.join(errors))
    shutil.copyfile(build / pdf, out / pdf)
    aux = (build / (source.stem + '.aux')).read_text()
    return dict(re.findall(r'\\newlabel\{([^}]+)\}\{\{([^{}]*)\}', aux))


def expand_inputs(text, root, active=()):
    """Follow literal body inputs in order, relative to the main TeX file."""
    def expand(match):
        path = (root / match[1]).resolve()
        if not path.suffix:
            path = path.with_suffix('.tex')
        if not path.is_relative_to(root) or path.suffix != '.tex' or path in active:
            raise ValueError(f'Invalid or recursive input: {path}')
        return expand_inputs(path.read_text(), root, active + (path,))

    return re.sub(r'(?m)^[ \t]*\\(?:input|include)\{([^}]+)\}', expand, text)


def diagrams(source, preamble, text, build, out):
    """Use the source's TikZ preamble and turn each drawing into a local SVG."""
    pictures = []

    def replace(match):
        pictures.append(match[0])
        return '\n\n' + r'\includegraphics{tikz-%d.svg}' % len(pictures) + '\n\n'

    text = re.sub(r'\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}', replace, text, flags=re.S)
    if pictures:
        tex = preamble + r"""
\usepackage[active,tightpage,xetex]{preview}
\PreviewEnvironment{tikzpicture}
\begin{document}
""" + '\n'.join(pictures) + r'\end{document}'
        (build / 'drawings.tex').write_text(tex)
        run('xelatex', '-no-shell-escape', '-halt-on-error', '-output-directory=' + build.name,
            build.name + '/drawings.tex', cwd=source.parent)
        for i in range(1, len(pictures) + 1):
            run('pdftocairo', '-svg', '-f', str(i), '-l', str(i),
                build / 'drawings.pdf', out / f'tikz-{i}.svg')
    return text


def copy_images(article, source, out):
    for i, image in enumerate(article.xpath('.//img | .//embed'), 1):
        name = image.get('src')
        if re.fullmatch(r'tikz-\d+\.svg', name) and (out / name).exists():
            headings = image.xpath('preceding::*[self::h2 or self::h3 or self::h4][1]')
            image.set('alt', headings[0].text_content() if headings else source.stem)
            continue
        path = (source.parent / name).resolve()
        if not path.suffix:
            path = next((path.with_suffix(ext) for ext in ('.pdf', '.png', '.jpg', '.eps')
                         if path.with_suffix(ext).is_file()), path)
        if not path.resolve().is_relative_to(source.parent) or not path.is_file():
            raise ValueError(f'Expected a local image: {name}')
        ext = path.suffix.lower()
        dest = out / f'image-{i}{ext}'
        if ext == '.pdf':
            dest = dest.with_suffix('.svg')
            run('pdftocairo', '-svg', '-f', '1', '-l', '1', path, dest)
        elif ext == '.eps':
            dest = dest.with_suffix('.png')
            run('gs', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-dEPSCrop', '-sDEVICE=pngalpha',
                '-r144', '-sOutputFile=' + str(dest), path)
        elif ext in ('.png', '.jpg', '.jpeg', '.svg'):
            shutil.copyfile(path, dest)
        else:
            raise ValueError(f'Unsupported image format: {name}')
        image.tag = 'img'
        image.set('src', dest.name)
        if image.get('alt') in (None, 'image'):
            image.set('alt', path.stem)


def read_tex(source, numbers, build, out):
    preamble, body = source.read_text().split(r'\begin{document}', 1)
    text = expand_inputs(body.split(r'\end{document}', 1)[0], source.parent)
    equations_src = text
    text = diagrams(source, preamble, text, build, out)
    # Leave print layout to XeLaTeX. Keep inline math commands and article metadata.
    declarations = re.findall(
        r'^\\(?:(?:newcommand|DeclareMathOperator)\{\\\w+\}(?:\[\d+\])?|title|author)\{[^\n]*\}$',
        preamble, re.M)
    adapter = source.with_suffix('.pandoc.tex')
    if adapter.exists():
        mappings = adapter.read_text()
        names = set(re.findall(r'\\newcommand\{(\\\w+)\}', mappings))
        declarations = [mappings] + [
            line for line in declarations
            if not any(line.startswith(r'\newcommand{' + name + '}') for name in names)
        ]
    text = re.sub(r'\\begin\{minipage\}(?:\[[tb]\])?\{[^}]+\}|\\end\{minipage\}|\\hfill',
                  '\n\n', text)
    text = text.replace(r'\centering', '').replace(r'\hrule', '')
    text = re.sub(r'\\pdfbookmark.*\n', '', text)
    text = re.sub(r'\\begin\{tabular\*\}.*?(lc+).*', r'\\begin{tabular}{\1}', text)
    text = text.replace(r'\end{tabular*}', r'\end{tabular}')
    text = re.sub(r'\\eqref\{([^}]+)\}', lambda m: r'\href{#%s}{(%s)}' %
                  (m[1], numbers[m[1]]), text)
    # Preserve one equation number per row of a numbered align block.
    text = re.sub(r'\\begin\{align\}(.*?)\\end\{align\}',
                  lambda m: '\n'.join(r'\[\begin{aligned}' + row + r'\end{aligned}\]'
                                       for row in m[1].split(r'\\')), text, flags=re.S)
    options = []
    for bib in re.findall(r'\\bibliography\{([^}]+)\}', text):
        options.extend(['--citeproc', '--bibliography=' + bib + '.bib'])
    args = ['pandoc', '-s', '-f', 'latex', '-t', 'html5', '--mathjax', '--wrap=none',
            '--shift-heading-level-by=1', *options]
    src = '\n'.join(declarations) + '\n' + r'\begin{document}' + text + r'\end{document}'
    page = html.document_fromstring(run(*args, input=src, cwd=source.parent))
    article = page.find('body')
    article.tag = 'main'
    # A final row can end with either a line break or the end of the table.
    tables = re.findall(r'\\begin\{tabular\}\{[^}]*\}(.*?)\\end\{tabular\}', text, re.S)
    expected_rows = [sum(bool(row.strip()) for row in table.replace(r'\hline', '').split(r'\\'))
                     for table in tables]
    if [len(t.findall('.//tr')) for t in article.iter('table')] != expected_rows:
        raise ValueError('Table or row lost in conversion')
    copy_images(article, source, out)
    for elem in article.xpath('.//*[@style]'):
        style = elem.get('style')
        if 'background-color:' in style:
            elem.set('class', 'contrast')
        if 'color:' in style:
            del elem.attrib['style']
    for link in article.xpath('.//a[@data-reference]'):
        label = link.get('data-reference')
        link.text = numbers.get(label, link.text)
    equations = re.findall(r'\\begin\{(equation|align|gather)\}(.*?)\\end\{\1\}', equations_src, re.S)
    labels = {label for _, block in equations for label in re.findall(r'\\label\{([^}]+)\}', block)}
    render_math(article, numbers)
    missing = labels - set(article.xpath('.//@id'))
    if missing:
        raise ValueError(f'Equation labels lost in conversion: {sorted(missing)}')
    return article


def render_math(root, numbers):
    """Render once, with no browser script or external font service."""
    formulas = root.xpath('//span[starts-with(@class, "math ")]')
    if not formulas:
        return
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


def write_site(source, out, lang, number_level):
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError(f'Use an empty output directory for each article: {out}')
    with tempfile.TemporaryDirectory(dir=source.parent, prefix='tex-build-') as tmp:
        build = Path(tmp)
        numbers = compile_pdf(source, build, out)
        article = read_tex(source, numbers, build, out)
    dist = Path(run('node', '-p', "require.resolve('katex')").strip()).parent
    shutil.copy(dist / 'katex.min.css', out)
    shutil.copy(dist.parent / 'LICENSE', out / 'KaTeX-LICENSE.txt')
    shutil.copytree(dist / 'fonts', out / 'fonts')
    shutil.copy(HERE / 'reading.css', out)
    if number_level:
        for n, heading in enumerate(article.iter(f'h{number_level}'), 1):
            heading.set('data-number', f'{n:02}')
    page = html.Element('html', lang=lang)
    head = etree.SubElement(page, 'head')
    etree.SubElement(head, 'meta', charset='utf-8')
    etree.SubElement(head, 'meta', name='viewport', content='width=device-width, initial-scale=1')
    title = article.find('.//h1')
    etree.SubElement(head, 'title').text = title.text_content() if title is not None else source.stem
    for css in ['katex.min.css', 'reading.css']:
        etree.SubElement(head, 'link', rel='stylesheet', href=css)
    body = etree.SubElement(page, 'body')
    nav = etree.SubElement(body, 'nav')
    author = article.find('.//p[@class="author"]')
    if author is not None:
        etree.SubElement(nav, 'b').text = author.text_content()
        author.drop_tree()
    etree.SubElement(nav, 'a', href=source.with_suffix('.pdf').name).text = 'PDF ↓'
    body.append(article)
    ids = set(page.xpath('//@id'))
    for ref in page.xpath('//a/@href'):
        if ref.startswith('#') and ref[1:] not in ids:
            raise ValueError('Broken anchor ' + ref)
    (out / 'index.html').write_bytes(html.tostring(page, encoding='utf-8', doctype='<!doctype html>'))


def verify(out):
    """Serve only the generated files, including the bundled math fonts."""
    from playwright.sync_api import sync_playwright

    def serve(route):
        path = (out / route.request.url.removeprefix('http://localhost/')).resolve()
        if path.is_relative_to(out) and path.is_file():
            route.fulfill(path=path)
        else:
            route.abort()

    with sync_playwright() as pw:
        chrome = shutil.which('google-chrome') or shutil.which('chromium')
        browser = pw.chromium.launch(executable_path=chrome)
        page = browser.new_page()
        page.route('**/*', serve)
        page.goto('http://localhost/index.html')
        for width in (390, 320):
            page.set_viewport_size({'width': width, 'height': 840})
            page.evaluate('document.fonts.ready')
            problems = page.evaluate("""() => {
                const problems = [...document.images].filter(i => !i.naturalWidth).map(i => i.src);
                if (document.querySelector('.katex-error')) problems.push('KaTeX error');
                if (document.documentElement.scrollWidth > innerWidth) {
                    problems.push('page width ' + document.documentElement.scrollWidth);
                    for (const el of document.querySelectorAll('h1,h2,h3,h4,p,blockquote,nav')) {
                        if (el.scrollWidth > el.clientWidth)
                            problems.push(el.tagName + ' ' + el.textContent.slice(0, 80));
                    }
                }
                return problems;
            }""")
            if problems:
                raise ValueError(f'At {width}px: {problems}')
        browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='LaTeX entry point')
    parser.add_argument('output', type=Path, help='New or empty site directory')
    parser.add_argument('--lang', default='ja', help='HTML language tag')
    parser.add_argument('--number-level', type=int, choices=range(1, 7), help='Heading level to number')
    args = parser.parse_args()
    write_site(args.source.resolve(), args.output.resolve(), args.lang, args.number_level)
    verify(args.output.resolve())
