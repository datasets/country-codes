"""Exercise the parser helper without running the script's network/build side effects."""
import ast
import copy
from pathlib import Path
import unittest
from lxml import html

ROOT = Path(__file__).resolve().parents[1]
# statoids.py currently fetches and writes on import. Compile only its pure helper.
source = ast.parse((ROOT / 'scripts/statoids.py').read_text())
helper = next(node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == 'cell_text')
namespace = {'copy': copy}
exec(compile(ast.Module(body=[helper], type_ignores=[]), 'cell_text', 'exec'), namespace)
cell_text = namespace['cell_text']


class CellTextTest(unittest.TestCase):
    def test_archived_source_code_boundaries(self):
        doc = html.fromstring((ROOT / 'archive/statoids-2026-12-10.html').read_bytes())
        expected = {'PS': {5: 'GZ,WE', 10: '91,267', 11: 'gz,wj'},
                    'RS': {5: 'RI,KV'}, 'SJ': {5: 'SV,JN'},
                    'DO': {12: '1-809,1-829,1-849'}}
        found = set()
        for row in doc.find_class('e') + doc.find_class('o'):
            cells = list(row.iterchildren())
            if len(cells) != 14:
                continue
            code = cells[1].text_content()
            if code in expected:
                found.add(code)
                for index, value in expected[code].items():
                    with self.subTest(country=code, column=index):
                        self.assertEqual(cell_text(cells[index]), value)
        self.assertEqual(found, set(expected))

    def test_footnotes_and_trailing_text(self):
        for markup, expected in [
            ('<td><code>ROS<a href="#note3">3</a></code></td>', 'ROS'),
            ('<td><code>SV<br>JN<a href="#note1">1</a></code></td>', 'SV,JN'),
            ('<td>123<a href="#note2">2</a> suffix</td>', '123 suffix'),
            ('<td><a href="country.html">AF</a></td>', 'AF'),
            ('<td>\u00a0</td>', '\u00a0'),
        ]:
            with self.subTest(markup=markup):
                cell = html.fromstring(markup)
                original = html.tostring(cell)
                self.assertEqual(cell_text(cell), expected)
                self.assertEqual(html.tostring(cell), original)


if __name__ == '__main__':
    unittest.main()
