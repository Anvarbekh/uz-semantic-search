from django.test import SimpleTestCase

from search.text import (
    chunk_text,
    clean_text,
    cyrillic_to_latin,
    for_embedding,
    normalize_apostrophes,
)


class ApostropheTests(SimpleTestCase):
    def test_all_lookalikes_become_one_apostrophe(self):
        for word in ["oʻzbek", "o‘zbek", "o’zbek", "o`zbek", "o'zbek"]:
            self.assertEqual(normalize_apostrophes(word), "o'zbek")


class TransliterationTests(SimpleTestCase):
    def test_basic_words(self):
        self.assertEqual(cyrillic_to_latin("ўзбек тили"), "o'zbek tili")
        self.assertEqual(cyrillic_to_latin("мамлакат ҳуқуқ"), "mamlakat huquq")
        self.assertEqual(cyrillic_to_latin("қишлоқ ғалла"), "qishloq g'alla")

    def test_digraphs_and_case(self):
        self.assertEqual(cyrillic_to_latin("Шаҳар"), "Shahar")
        self.assertEqual(cyrillic_to_latin("Чирчиқ"), "Chirchiq")
        self.assertEqual(cyrillic_to_latin("Ёш"), "Yosh")

    def test_e_at_word_start_is_ye(self):
        self.assertEqual(cyrillic_to_latin("етти"), "yetti")
        self.assertEqual(cyrillic_to_latin("Европа"), "Yevropa")
        self.assertEqual(cyrillic_to_latin("мева"), "meva")

    def test_latin_passes_through(self):
        self.assertEqual(cyrillic_to_latin("ish haqi qanday"), "ish haqi qanday")

    def test_for_embedding_unifies_script_and_apostrophe(self):
        self.assertEqual(for_embedding("Ўзбекистон"), for_embedding("Oʻzbekiston"))


class CleanTextTests(SimpleTestCase):
    def test_unwraps_lines_and_joins_hyphenated_words(self):
        raw = "Ish haqi har oy to'lana-\nmasa, xodim shikoyat qiladi.\nBu qoida hamma uchun."
        self.assertEqual(
            clean_text(raw),
            "Ish haqi har oy to'lanamasa, xodim shikoyat qiladi. Bu qoida hamma uchun.",
        )

    def test_keeps_paragraph_breaks(self):
        self.assertEqual(clean_text("Birinchi abzas.\n\nIkkinchi abzas."), "Birinchi abzas.\nIkkinchi abzas.")


class ChunkTests(SimpleTestCase):
    def test_short_text_is_one_chunk(self):
        text = "Bu qisqa matn. Unda ikkita gap bor."
        self.assertEqual(chunk_text(text), [text])

    def test_chunks_respect_max_and_overlap(self):
        sentences = [f"Bu {i}-gap bo'lib, unda biroz ma'no bor." for i in range(40)]
        chunks = chunk_text(" ".join(sentences), max_chars=200, overlap=60)
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(len(c) <= 200 for c in chunks))
        # overlap: the last sentence of a chunk starts the next one
        first_last = chunks[0].split(". ")[-1][:10]
        self.assertIn(first_last, chunks[1])

    def test_no_text_is_lost(self):
        sentences = [f"Gap raqami {i} shu yerda." for i in range(30)]
        chunks = chunk_text(" ".join(sentences), max_chars=150, overlap=40)
        joined = " ".join(chunks)
        for s in sentences:
            self.assertIn(s, joined)

    def test_very_long_sentence_is_split_on_words(self):
        text = " ".join(["so'z"] * 300)
        chunks = chunk_text(text, max_chars=100, overlap=0)
        self.assertTrue(all(len(c) <= 100 for c in chunks))

    def test_tiny_fragments_are_dropped(self):
        self.assertEqual(chunk_text("12"), [])
        self.assertEqual(chunk_text(""), [])
