import unittest
from unittest.mock import patch

from lxml import html

from review import inspect
from translate import translate


class ReviewTests(unittest.TestCase):
    def test_unannounced_noise(self):
        old = r'ジャイロ出力を $u=\omega+b+n_g$ とする．'
        self.assertIn('n_g', list(inspect(old, set()))[0][1])
        introduction = r'先ほど省いた測定雑音を $n_g$ と書く．'
        self.assertFalse(list(inspect(introduction + old, set())))

    def test_equation_first(self):
        topic = '\\topic{予測}\n'
        self.assertTrue(list(inspect(topic + '\\[\n', set())))
        self.assertFalse(list(inspect(topic + '次の角度を求める．\n\\[\n', set())))


class TranslationTests(unittest.TestCase):
    @patch('translate.ask')
    def test_preserve_nodes_and_escape_responses(self, ask):
        ask.return_value = {'0': '<test> ⟦0⟧ ⟦1⟧'}
        root = html.fragment_fromstring('<p>角度<span class="math inline">x</span><a href="#eq:one">1</a></p>')
        translate(root, 'en', 'dummy')
        self.assertEqual(root.find('span').text, 'x')
        self.assertEqual(root.find('a').get('href'), '#eq:one')
        self.assertIn(b'&lt;test&gt;', html.tostring(root))

    @patch('translate.ask')
    def test_dropped_math_rejected(self, ask):
        ask.return_value = {'0': 'incomplete'}
        root = html.fragment_fromstring('<p>予測<span class="math inline">x</span></p>')
        with self.assertRaises(ValueError):
            translate(root, 'en', 'dummy')
