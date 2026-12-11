"""Lexical groups, multiline protection and real Qt UTF-16 formatting offsets."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_editor import APP
from apps.desktop.editor import CodeEditor
from apps.desktop.syntax_tokens import syntax_spans
from apps.desktop.theme_tokens import colors


class SyntaxTests(unittest.TestCase):
    def token(self, text, fragment, language='cpp', previous=''):
        start = text.index(fragment)
        spans, _ = syntax_spans(text, language, previous)
        return next((token for a, b, token in spans if a <= start < b), None)

    def test_cpp_groups(self):
        text = 'const vector<int> values = {42}; std::cout << solve(values);'
        for fragment, token in [('const', 'keyword'), ('vector', 'type'), ('int', 'type'),
                                ('values', 'variable'), ('=', 'operator'), ('{', 'bracket'),
                                ('42', 'number'), ('std', 'namespace'), ('cout', 'builtin'),
                                ('<<', 'operator'), ('solve', 'function')]:
            self.assertEqual(self.token(text, fragment), token, fragment)
        self.assertEqual(self.token('#define LIMIT 100', 'LIMIT'), 'constant')
        self.assertEqual(self.token('#define LIMIT 100', '#define'), 'preprocessor')
        self.assertEqual(self.token('#include <bits/stdc++.h>', '<bits'), 'string')
        self.assertEqual(self.token('using namespace std;', 'namespace'), 'keyword')
        self.assertEqual(self.token('using namespace std;', 'std'), 'namespace')

    def test_python_groups_and_imports(self):
        text = 'result = max(int(value), LIMIT) if value is not None else False'
        for fragment, token in [('result', 'variable'), ('=', 'operator'), ('max', 'builtin'),
                                ('int', 'type'), ('LIMIT', 'constant'), ('if', 'keyword'),
                                ('None', 'constant'), ('False', 'constant')]:
            self.assertEqual(self.token(text, fragment, 'python'), token, fragment)
        self.assertEqual(self.token('@functools.cache', '@functools', 'python'), 'decorator')
        self.assertEqual(self.token('from math import sqrt', 'math', 'python'), 'namespace')
        self.assertEqual(self.token('import os, sys as system', 'sys', 'python'), 'namespace')
        self.assertEqual(self.token('def solve(x):', 'solve', 'python'), 'function')

    def test_declared_types_and_aliases(self):
        for text, fragment in [('struct node {', 'node'), ('class Person:', 'Person'),
                               ('enum class Color {', 'Color'), ('using index_t = int;', 'index_t'),
                               ('template<typename T>', 'T')]:
            self.assertEqual(self.token(text, fragment), 'type')

    def test_strings_and_comments_cannot_activate_other_rules(self):
        for text, language in [('"/* not a comment */" int n;', 'cpp'),
                               ('"// not a comment" int n;', 'cpp'),
                               ('"# not a comment" + value', 'python')]:
            spans, state = syntax_spans(text, language)
            self.assertEqual(state, '')
            literal_end = text.index('"', 1)+1
            literal = [(a, b, t) for a, b, t in spans if a < literal_end]
            self.assertEqual(literal, [(0, literal_end, 'string')])
        for text, language in [('// " /* ', 'cpp'), ('# """ ', 'python')]:
            self.assertEqual(syntax_spans(text, language), ([(0, len(text), 'comment')], ''))

    def test_multiline_cpp_comment_closes_before_code(self):
        _, state = syntax_spans('/* comment', 'cpp')
        self.assertEqual(state, 'comment')
        spans, state = syntax_spans('still */ int value;', 'cpp', state)
        self.assertEqual(state, '')
        self.assertIn((0, 8, 'comment'), spans)
        self.assertIn((9, 12, 'type'), spans)

    def test_both_python_triple_quote_forms_and_blank_lines(self):
        for quote in ('"""', "'''"):
            _, state = syntax_spans(quote + 'doc', 'python')
            spans, same = syntax_spans('', 'python', state)
            self.assertEqual(same, state)
            self.assertEqual(spans, [])
            text = '# still string ' + quote + ' + len(values)'
            spans, state = syntax_spans(text, 'python', state)
            self.assertEqual(state, '')
            self.assertEqual(spans[0], (0, text.index(quote)+3, 'string'))
            self.assertEqual(self.token(text, 'len', 'python', same), 'builtin')

    def test_cpp_raw_string_delimiter_and_embedded_comment_markers(self):
        text = 'auto text = R"tag(" // /*)tag"; int n;'
        spans, state = syntax_spans(text, 'cpp')
        self.assertEqual(state, '')
        self.assertEqual(self.token(text, '//'), 'string')
        self.assertEqual(self.token(text, 'int'), 'type')
        _, state = syntax_spans('R"code(first', 'cpp')
        self.assertEqual(state, 'raw:code')
        text = 'second )code"; int n;'
        self.assertEqual(self.token(text, 'second', previous=state), 'string')
        self.assertEqual(self.token(text, 'int', previous=state), 'type')
        self.assertEqual(syntax_spans(text, 'cpp', state)[1], '')

    def test_numeric_bases_separators_and_exponents(self):
        for text, language in [("1'000'000", 'cpp'), ('0xffULL', 'cpp'), ('0b1010', 'cpp'),
                               ('1.25e-3', 'cpp'), ('1_000', 'python'), ('0o755', 'python'),
                               ('.5', 'python'), ('3.5j', 'python')]:
            spans, state = syntax_spans(text, language)
            self.assertEqual(spans, [(0, len(text), 'number')], text)
            self.assertEqual(state, '', text)

    def test_qt_color_offsets_after_non_bmp_character(self):
        editor = CodeEditor()
        try:
            text = 'auto message = "😀"; int count = 2;'
            editor.setPlainText(text)
            editor.highlighter.rehighlight()
            start = len(text[:text.index('int')].encode('utf-16-le'))//2
            spans = editor.document().firstBlock().layout().formats()
            formatting = next(f.format for f in spans if f.start <= start < f.start+f.length)
            self.assertEqual(formatting.foreground().color().name(), colors()['type'])
            self.assertEqual(formatting.fontWeight(), 900)
            self.assertEqual(editor.toPlainText(), text)
        finally:
            editor.close()
            editor.deleteLater()

    def test_updating_multiline_comment_rehighlights_following_block(self):
        editor = CodeEditor()
        try:
            editor.setPlainText('/* comment\nint value;')
            editor.highlighter.rehighlight()
            block = editor.document().findBlockByNumber(1)
            formats = block.layout().formats()
            self.assertEqual(formats[0].format.foreground().color().name(), colors()['comment'])
            cursor = editor.textCursor()
            cursor.setPosition(len('/* comment'))
            cursor.insertText(' */')
            APP.processEvents()
            formats = block.layout().formats()
            formatting = formats[0].format
            self.assertEqual(formatting.foreground().color().name(), colors()['type'])
        finally:
            editor.close()
            editor.deleteLater()


if __name__ == '__main__':
    unittest.main(verbosity=2)
