"""The search itself: question -> vector -> nearest chunks in Postgres."""

from dataclasses import dataclass

from django.conf import settings
from pgvector.django import CosineDistance

from . import embeddings
from .models import Chunk, Document
from .text import for_embedding

MAX_QUERY_CHARS = 500
# We fetch more rows than we show, because neighbouring chunks of the same page
# often both match and we want the 10 results to be 10 different places.
OVERFETCH = 5


@dataclass
class Hit:
    document: Document
    page: int
    text: str
    similarity: float  # 0..100


def search(query: str, limit: int | None = None) -> list[Hit]:
    limit = limit or settings.RESULT_LIMIT
    query = query.strip()[:MAX_QUERY_CHARS]
    if not query:
        return []

    vector = embeddings.embed_query(for_embedding(query))
    rows = (
        Chunk.objects.filter(document__status=Document.Status.READY)
        .select_related("document")
        .annotate(distance=CosineDistance("embedding", vector))
        .order_by("distance")[: limit * OVERFETCH]
    )

    hits: list[Hit] = []
    seen: set[tuple[int, int]] = set()
    for chunk in rows:
        place = (chunk.document_id, chunk.page)
        if place in seen:
            continue
        seen.add(place)
        # cosine distance = 1 - cosine similarity
        similarity = max(0.0, 1.0 - chunk.distance) * 100
        hits.append(Hit(chunk.document, chunk.page, chunk.text, round(similarity, 1)))
        if len(hits) == limit:
            break
    return hits  # already ordered by distance, i.e. best first
