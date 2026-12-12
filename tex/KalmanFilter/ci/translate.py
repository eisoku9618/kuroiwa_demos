"""Translate prose only. The original DOM owns every link, formula and drawing."""
import re

from lxml import etree

from ai import ask

JAPANESE = re.compile('[ぁ-ヿ一-鿿]')
MARKER = re.compile(r'⟦\d+⟧')
TEXT = re.compile(r'\\text\{([^{}]+)\}')


def batch(key, lang, strings):
    target = {'en': 'English', 'zh-Hans': 'Simplified Chinese'}[lang]
    prompt = f"""Translate Japanese IMU and Kalman filter lecture notes into {target}.
Keep technical terms consistent and preserve all quantities. Return plain text only.
Each key is one passage. Keep every ⟦number⟧ marker exactly once and in order.
These stand for formulas, references or inline elements, never translate them.
Retain natural spacing around them. Do not add explanations."""
    translated = {}
    # Retry just the entries with damaged placeholders, once.
    for _ in range(2):
        todo = {str(i): s for i, s in enumerate(strings) if s not in translated}
        if not todo:
            break
        result = ask(key, prompt, todo, {i: {'type': 'string'} for i in todo})
        for i, s in todo.items():
            value = result[i]
            if (value.strip() and MARKER.findall(s) == MARKER.findall(value)
                    and not re.search('[ぁ-んァ-ヶ]', value)
                    and (lang != 'en' or not JAPANESE.search(value))):
                translated[s] = value
    if len(translated) != len(strings):
        raise ValueError('Missing translation or damaged formula placeholders')
    return translated


def translate(root, lang, key):
    passages = {}
    labels = set()
    for node in root.iter():
        if node.tag == 'img':
            labels.update(node.get('data-labels', '').split('|'))
            labels.add(node.get('alt'))
        elif node.get('class', '').startswith('math '):
            labels.update(TEXT.findall(node.text))
        else:
            text = (node.text or '') + ''.join(
                f'⟦{i}⟧' + (child.tail or '') for i, child in enumerate(node))
            if JAPANESE.search(text):
                passages[node] = text

    strings = list(dict.fromkeys([*passages.values(), *sorted(labels - {''})]))
    lookup = {}
    for i in range(0, len(strings), 32):
        lookup.update(batch(key, lang, strings[i:i + 32]))
    for node, original in passages.items():
        parts = MARKER.split(lookup[original])
        node.text = parts[0]
        for child, tail in zip(node, parts[1:], strict=True):
            child.tail = tail

    def math_label(m):
        value = lookup[m[1]]
        if not re.fullmatch(r'[\w .()‐–-]+', value):
            raise ValueError('Unsafe math label')
        return r'\text{' + value + '}'

    for formula in root.xpath('//span[starts-with(@class,"math ")]'):
        formula.text = TEXT.sub(math_label, formula.text)
    for img in root.iter('img'):
        img.set('alt', lookup[img.get('alt')])
        if img.get('data-labels'):
            legend = etree.Element('small')
            legend.text = ' · '.join(f'{s} — {lookup[s]}' for s in img.get('data-labels').split('|'))
            img.addnext(legend)
