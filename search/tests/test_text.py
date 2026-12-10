from django.test import SimpleTestCase

from search.text import (
    chunk_text,
    clean_text,
    cyrillic_to_latin,
    for_embedding,
    is_noise,
    keyword_form,
    normalize_apostrophes,
    query_terms,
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
        self.assertEqual(chunk_text("маълумотларнинг хусусияти ҳамда"), [])


class NoiseTests(SimpleTestCase):
    def test_reference_list_with_links_is_noise(self):
        refs = (
            "NTA: 073167959 (http://data.bibliotheken.nl/id/thes/p073167959) · SELIBR: 259304 "
            "(https://libris.kb.se/auth/259304) · SUDOC: 027333868 (https://www.idref.fr/027333868)"
        )
        self.assertTrue(is_noise(refs))

    def test_number_table_is_noise(self):
        self.assertTrue(is_noise("2019 1 234 567 2020 1 245 890 2021 1 260 001 2022 1 270 345 jami"))

    def test_normal_text_is_kept(self):
        self.assertFalse(is_noise("243-modda. Mehnatga haq to'lash ish beruvchi tomonidan har oyda amalga oshiriladi."))
        self.assertFalse(is_noise("Aholisi 375,0 ming kishi (2026.07.01). Ko'chalar soni 622 ta, asosiy magistrallari bor."))

    def test_one_link_in_prose_is_kept(self):
        self.assertFalse(is_noise("Batafsil ma'lumot rasmiy saytda berilgan: https://lex.uz, u yerda qonun matni to'liq."))


class KeywordTests(SimpleTestCase):
    def test_query_terms_skip_short_and_common_words(self):
        self.assertEqual(query_terms("ish haqi qanday hisoblanadi"), [("haqi", 8)])
        self.assertEqual(query_terms("oylik qachon beriladi"), [("oylik", 9)])

    def test_spelling_variants_meet(self):
        self.assertEqual(keyword_form("бюджет"), keyword_form("byudjet"))
        self.assertEqual(keyword_form("byudjet"), keyword_form("budjet"))


class ShortTailTests(SimpleTestCase):
    def test_short_heading_at_page_end_joins_previous_chunk(self):
        long_a = "Birinchi gap " + "juda uzun so'zlar bilan davom etadi " * 9 + "."
        long_b = "Ikkinchi gap " + "yana ko'p so'zlardan iborat bo'ladi " * 15 + "."
        text = f"{long_a} {long_b} 31-bob. Umumiy qoidalar."
        chunks = chunk_text(text, max_chars=600, overlap=120)
        self.assertTrue(chunks[-1].endswith("31-bob. Umumiy qoidalar."))
        self.assertGreater(len(chunks[-1]), 100)

    def test_heading_before_a_long_sentence_is_not_a_chunk_of_its_own(self):
        long_a = "Birinchi gap " + "juda uzun so'zlar bilan davom etadi " * 9 + "."
        long_b = "Ikkinchi gap " + "yana ko'p so'zlardan iborat bo'ladi " * 15 + "."
        chunks = chunk_text(f"{long_a} 31-bob. Umumiy qoidalar 527-modda. {long_b}", max_chars=600, overlap=120)
        self.assertTrue(all(len(c) >= 50 for c in chunks), chunks)

    def test_no_chunk_only_repeats_the_previous_one(self):
        short = "Qisqa gap shu yerda."
        long_b = "Uzun gap " + "ko'p so'zlardan iborat bo'lib davom etadi " * 13 + "."
        chunks = chunk_text(" ".join([short] * 20 + [long_b]), max_chars=600, overlap=120)
        for prev, nxt in zip(chunks, chunks[1:]):
            self.assertNotIn(nxt, prev)
