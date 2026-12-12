"""Exercise the publisher with a complete article and an independent small document."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lxml import html

import publish


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.out = self.root / 'site'

    def test_existing_example(self):
        source = publish.HERE.parents[1] / 'tex/example/example.tex'
        publish.write_site(source, self.out, 'ja', None)
        doc = html.parse(str(self.out / 'index.html'))
        self.assertIn('XeLaTeX', doc.findtext('head/title'))
        self.assertEqual(doc.xpath('//nav/a/@href'), ['example.pdf'])
        pdf_text = publish.run('pdftotext', self.out / 'example.pdf', '-')
        self.assertNotIn('??', pdf_text)
        self.assertEqual(len(doc.xpath('//h2')), 3)
        self.assertEqual(len(doc.xpath('//img')), 4)
        self.assertTrue(doc.xpath('//pre//code'))
        self.assertTrue(doc.xpath('//*[@id="ref-test"]'))
        publish.verify(self.out)

    def test_plain_article_without_adapter(self):
        source = self.root / 'areas.tex'
        source.write_text(r"""\documentclass{article}
\usepackage{amsmath}
\title{Areas}
\author{A. Reader}
\begin{document}
\maketitle
This text precedes the included section.
\input{circle}
See equation \eqref{area}.
\end{document}""")
        (self.root / 'circle.tex').write_text(r"""\section{Circle}
\begin{equation}\label{area}
A = \pi r^2
\end{equation}""")
        publish.write_site(source, self.out, 'en', None)
        doc = html.parse(str(self.out / 'index.html'))
        self.assertEqual(doc.getroot().get('lang'), 'en')
        self.assertEqual(doc.findtext('head/title'), 'Areas')
        self.assertIn('precedes', doc.find('body/main').text_content())
        self.assertEqual(doc.findtext('.//h2'), 'Circle')
        self.assertEqual(doc.xpath('//nav/a/@href'), ['areas.pdf'])
        self.assertEqual(doc.xpath('//a[@href="#area"]/text()'), ['(1)'])
        self.assertTrue(doc.xpath('//*[@class="katex"]'))
        self.assertFalse((self.root / 'areas.pdf').exists())
        pdf_text = publish.run('pdftotext', self.out / 'areas.pdf', '-')
        self.assertIn('See equation (1)', ' '.join(pdf_text.split()))
        with self.assertRaisesRegex(ValueError, 'empty output directory'):
            publish.write_site(source, self.out, 'en', None)

    def test_recursive_inputs_are_rejected(self):
        (self.root / 'a.tex').write_text(r'\input{b}')
        (self.root / 'b.tex').write_text(r'\input{a.tex}')
        with self.assertRaisesRegex(ValueError, 'recursive input'):
            publish.expand_inputs(r'\input{a}', self.root)


if __name__ == '__main__':
    unittest.main()
