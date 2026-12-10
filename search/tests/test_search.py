"""Search, ingest and views against a real PostgreSQL + pgvector database.

The embedding model is replaced by fixed vectors, so these tests check our logic
(ranking, de-duplication, statuses), not the model's quality, and run in seconds.

Run inside Docker:  docker compose run --rm web python manage.py test
"""

import math
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from search import ingest, services
from search.models import Chunk, Document

DIM = 768
SAMPLE_PDF = Path(__file__).resolve().parents[2] / "sample_docs" / "Ish_haqi.pdf"


def unit(*weights: float) -> list[float]:
    """A unit vector whose first components are `weights` (the rest are zero)."""
    v = list(weights) + [0.0] * (DIM - len(weights))
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v]


def make_doc(name="kitob.pdf", status=Document.Status.READY):
    return Document.objects.create(name=name, file=f"documents/{name}", status=status)


class SearchTests(TestCase):
    def setUp(self):
        self.doc = make_doc()
        # query vector = (1, 0); cosine similarity with (a, b) = a / |(a, b)|
        Chunk.objects.create(document=self.doc, page=1, text="eng yaqin", embedding=unit(1, 0.1))
        Chunk.objects.create(document=self.doc, page=2, text="o'rtacha", embedding=unit(1, 1))
        Chunk.objects.create(document=self.doc, page=3, text="uzoq", embedding=unit(0.1, 1))
        self.query = mock.patch("search.embeddings.embed_query", return_value=unit(1, 0))
        self.query.start()

    def tearDown(self):
        self.query.stop()

    def test_results_are_sorted_by_similarity(self):
        hits = services.search("savol")
        self.assertEqual([h.page for h in hits], [1, 2, 3])
        sims = [h.similarity for h in hits]
        self.assertEqual(sims, sorted(sims, reverse=True))

    def test_similarity_is_cosine_in_percent(self):
        hits = services.search("savol")
        self.assertAlmostEqual(hits[1].similarity, 100 / math.sqrt(2), places=1)  # 70.7

    def test_one_result_per_page(self):
        Chunk.objects.create(document=self.doc, page=1, text="shu sahifa yana", embedding=unit(1, 0.2))
        hits = services.search("savol")
        self.assertEqual([h.page for h in hits], [1, 2, 3])
        self.assertEqual(hits[0].text, "eng yaqin")  # the better chunk of page 1 wins

    def test_documents_not_ready_are_ignored(self):
        pending = make_doc("yangi.pdf", status=Document.Status.PROCESSING)
        Chunk.objects.create(document=pending, page=1, text="hali tayyor emas", embedding=unit(1, 0))
        self.assertNotIn("hali tayyor emas", [h.text for h in services.search("savol")])

    def test_limit_is_ten(self):
        for page in range(4, 20):
            Chunk.objects.create(document=self.doc, page=page, text=f"sahifa {page}", embedding=unit(1, 0.5))
        self.assertEqual(len(services.search("savol")), 10)

    def test_empty_query_returns_nothing(self):
        self.assertEqual(services.search("   "), [])


def fake_passages(texts):
    return [unit(1, i % 7) for i, _ in enumerate(texts)]


@override_settings(MEDIA_ROOT="/tmp/test-media")
class IngestTests(TestCase):
    def test_real_pdf_becomes_ready_with_chunks(self):
        with open(SAMPLE_PDF, "rb") as f:
            doc = Document.objects.create(
                name="Ish_haqi.pdf",
                file=SimpleUploadedFile("Ish_haqi.pdf", f.read(), content_type="application/pdf"),
            )
        with mock.patch("search.embeddings.embed_passages", side_effect=fake_passages):
            self.assertTrue(ingest.run_one())

        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.READY, doc.error)
        self.assertEqual(doc.pages, 4)
        self.assertGreater(doc.chunks_count, 3)
        self.assertEqual(doc.chunks.count(), doc.chunks_count)
        self.assertTrue(doc.chunks.filter(text__icontains="ish haqi").exists())
        self.assertFalse(ingest.run_one())  # queue is empty now

    def test_broken_pdf_is_marked_failed(self):
        doc = Document.objects.create(
            name="buzuq.pdf",
            file=SimpleUploadedFile("buzuq.pdf", b"%PDF-1.4 this is not really a pdf"),
        )
        ingest.run_one()
        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.FAILED)
        self.assertTrue(doc.error)


@override_settings(MEDIA_ROOT="/tmp/test-media")
class ViewTests(TestCase):
    def test_page_renders_in_uzbek(self):
        response = self.client.get(reverse("index"))
        self.assertContains(response, "Qidirish")
        self.assertContains(response, "Hujjatlar")

    def test_upload_accepts_pdf_and_rejects_other_files(self):
        pdf = SimpleUploadedFile("hujjat.pdf", b"%PDF-1.4\n...", content_type="application/pdf")
        txt = SimpleUploadedFile("eslatma.txt", b"salom", content_type="text/plain")
        self.client.post(reverse("upload"), {"files": [pdf, txt]})
        self.assertEqual(list(Document.objects.values_list("name", "status")), [("hujjat.pdf", "pending")])

    def test_delete_removes_document_and_chunks(self):
        doc = make_doc()
        Chunk.objects.create(document=doc, page=1, text="matn", embedding=unit(1))
        self.client.post(reverse("delete", args=[doc.pk]))
        self.assertFalse(Document.objects.exists())
        self.assertFalse(Chunk.objects.exists())

    def test_search_page_shows_file_page_and_percent(self):
        doc = make_doc("qollanma.pdf")
        Chunk.objects.create(document=doc, page=7, text="Maosh har oyda hisoblanadi", embedding=unit(1))
        with mock.patch("search.embeddings.embed_query", return_value=unit(1)):
            response = self.client.get(reverse("index"), {"q": "ish haqi"})
        self.assertContains(response, "qollanma.pdf")
        self.assertContains(response, "7-sahifa")
        self.assertContains(response, "100.0%")


@override_settings(MEDIA_ROOT="/tmp/test-media")
class WeakMatchTests(TestCase):
    def test_warns_when_best_result_is_weak(self):
        doc = make_doc()
        Chunk.objects.create(document=doc, page=1, text="boshqa mavzu", embedding=unit(1, 1.5))  # cos 0.55
        with mock.patch("search.embeddings.embed_query", return_value=unit(1)):
            response = self.client.get(reverse("index"), {"q": "budjet"})
        self.assertContains(response, "Kuchli moslik topilmadi")

    def test_no_warning_for_strong_match(self):
        doc = make_doc()
        Chunk.objects.create(document=doc, page=1, text="davlat byudjeti", embedding=unit(1))
        with mock.patch("search.embeddings.embed_query", return_value=unit(1)):
            response = self.client.get(reverse("index"), {"q": "byudjet"})
        self.assertNotContains(response, "Kuchli moslik topilmadi")

