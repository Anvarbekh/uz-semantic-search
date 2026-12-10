"""PDF -> pages -> chunks -> vectors -> database."""

import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import embeddings
from .models import Chunk, Document
from .text import chunk_text, clean_text, for_embedding, is_noise

log = logging.getLogger(__name__)

EMBED_BATCH = 64


class IngestError(Exception):
    """A problem with the PDF itself. The message is shown to the user (in Uzbek)."""


def extract_pages(path: str) -> list[tuple[int, str]]:
    """Return [(page_number, raw_text)], page numbers start at 1."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            # Many PDFs are "encrypted" with an empty password just to block editing.
            if not reader.decrypt(""):
                raise IngestError("PDF parol bilan himoyalangan")
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError("Fayl ochilmadi: PDF buzilgan yoki parol bilan himoyalangan") from exc

    pages = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:  # one broken page must not lose the whole book
            log.warning("could not read page %d of %s", number, path)
            text = ""
        pages.append((number, text))
    return pages


def build_chunks(pages: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
    """Return [(page, position_on_page, text)]. Chunks never cross a page border,
    so the page number we show is always exact."""
    result = []
    for page_number, raw in pages:
        pieces = chunk_text(
            clean_text(raw),
            max_chars=settings.CHUNK_MAX_CHARS,
            overlap=settings.CHUNK_OVERLAP_CHARS,
        )
        pieces = [p for p in pieces if not is_noise(p)]
        result.extend((page_number, i, piece) for i, piece in enumerate(pieces))
    return result


def process_document(doc: Document) -> None:
    """Index one document. Raises IngestError for a bad PDF; sets status itself."""
    pages = extract_pages(doc.file.path)
    chunks = build_chunks(pages)
    if not chunks:
        raise IngestError("PDF'dan matn topilmadi (ehtimol bu skaner qilingan rasm, OCR kerak)")

    # Embed the Latin-script, apostrophe-normalised form; keep the original text for display.
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start : start + EMBED_BATCH]
        vectors.extend(embeddings.embed_passages([for_embedding(text) for _, _, text in batch]))

    with transaction.atomic():
        # The user may have deleted the document while we were working.
        current = Document.objects.select_for_update().filter(pk=doc.pk).first()
        if current is None:
            return
        current.chunks.all().delete()
        Chunk.objects.bulk_create(
            [
                Chunk(document=current, page=page, position=pos, text=text, embedding=vec)
                for (page, pos, text), vec in zip(chunks, vectors)
            ],
            batch_size=500,
        )
        current.status = Document.Status.READY
        current.error = ""
        current.pages = len(pages)
        current.chunks_count = len(chunks)
        current.save(update_fields=["status", "error", "pages", "chunks_count"])
    log.info("indexed %s: %d pages, %d chunks", doc.name, len(pages), len(chunks))


def mark_failed(doc: Document, message: str) -> None:
    Document.objects.filter(pk=doc.pk).update(status=Document.Status.FAILED, error=message[:500])


def claim_next() -> Document | None:
    """Take the oldest pending document. skip_locked lets several workers run
    side by side without picking the same file."""
    with transaction.atomic():
        doc = (
            Document.objects.select_for_update(skip_locked=True)
            .filter(status=Document.Status.PENDING)
            .order_by("id")
            .first()
        )
        if doc is None:
            return None
        doc.status = Document.Status.PROCESSING
        doc.processing_started_at = timezone.now()
        doc.save(update_fields=["status", "processing_started_at"])
        return doc


def run_one() -> bool:
    """Process one pending document. Returns False when the queue is empty."""
    doc = claim_next()
    if doc is None:
        return False
    try:
        process_document(doc)
    except IngestError as exc:
        mark_failed(doc, str(exc))
    except Exception as exc:  # never let one bad file stop the worker
        log.exception("failed to index %s", doc.name)
        mark_failed(doc, f"Kutilmagan xato: {exc}")
    return True
