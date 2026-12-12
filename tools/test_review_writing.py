import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import review_writing as review


class WritingTests(unittest.TestCase):
    guide = review.GUIDE.read_text()

    def check(self, source, guide=None):
        lines = [('example.md', n, line) for n, line in enumerate(source.splitlines(), 1)]
        return list(review.inspect(lines, guide or self.guide))

    def test_guide_controls_offline_feedback(self):
        original = review.questions(self.guide)[review.PURPOSE]
        edited = self.guide.replace(original, 'What is being measured?')
        self.assertEqual(self.check('## Length\n$$x=1$$', edited),
                         [('example.md', 2, 'What is being measured?')])
        with self.assertRaises(ValueError):
            review.questions(self.guide.replace(original, ''))

    def test_unannounced_noise(self):
        old = r'ジャイロ出力を $u=\omega+b+n_g$ とする．'
        self.assertIn('n_g', self.check(old)[0][2])
        self.assertFalse(self.check('省いた測定雑音を $n_g$ と書く．\n' + old))

    def test_transition_in_both_languages(self):
        self.assertEqual(self.check('$$x=2$$\n$$y=4$$')[0][1], 2)
        for line in ('Square both sides.', '両辺を二乗する．'):
            self.assertFalse(self.check(f'$$x=2$$\n{line}\n$$y=4$$'))

    def test_sources_in_reading_order(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(review, 'ROOT', Path(tmp)):
            root = Path(tmp)
            main = root / 'main.tex'
            main.write_text('\\input{intro}\n\\input{example.tex}\n')
            (root / 'intro.tex').write_text('Let $n_s$ denote the scatter.')
            example = root / 'example.tex'
            example.write_text('\\section{Readings}\n% comment\n\\[y=m+b+n_s\\]')
            hits = list(review.inspect(review.read_sources(main), self.guide))
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0][:2], ('example.tex', 3))
            example.write_text('\\input{main}')
            with self.assertRaises(ValueError):
                list(review.read_sources(main))

    def test_ignore_literal_examples(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(review, 'ROOT', Path(tmp)):
            md = Path(tmp) / 'sample.md'
            md.write_text('~~~tex\n# Title\n$$x=n_s$$\n~~~\n# Results\nWe measure mass.\n$$x=1$$')
            self.assertFalse(list(review.inspect(review.read_sources(md), self.guide)))


if __name__ == '__main__':
    unittest.main()
