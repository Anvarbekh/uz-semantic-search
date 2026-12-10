from django.test import SimpleTestCase

from search.templatetags.search_extras import highlight


class HighlightTests(SimpleTestCase):
    def test_marks_word_with_uzbek_endings(self):
        html = highlight("Maoshi har oy to'lanadi, maoshlar oshdi.", "maosh")
        self.assertEqual(html.count("<mark>"), 2)

    def test_latin_query_marks_cyrillic_text(self):
        html = highlight("Ходимнинг иш ҳақи миқдори", "ish haqi qanday hisoblanadi")
        self.assertIn("<mark>ҳақи</mark>", html)

    def test_question_words_are_not_marked(self):
        self.assertNotIn("<mark>", highlight("Bu qanday ishlaydi", "qanday"))

    def test_text_is_escaped(self):
        html = highlight("<script>alert(1)</script> soliq", "soliq")
        self.assertNotIn("<script>", html)
        self.assertIn("<mark>soliq</mark>", html)

    def test_a_different_longer_word_is_not_marked(self):
        html = highlight("иш ҳақи ва ҳақиқатда", "ish haqi")
        self.assertIn("<mark>ҳақи</mark>", html)
        self.assertNotIn("<mark>ҳақиқатда</mark>", html)
