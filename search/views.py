import logging

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .models import Document
from .services import MAX_QUERY_CHARS, search

log = logging.getLogger(__name__)


def _documents_context():
    docs = list(Document.objects.all())
    return {
        "documents": docs,
        "any_busy": any(d.is_busy for d in docs),
        "not_ready": sum(1 for d in docs if not d.is_ready),
    }


@require_GET
def index(request):
    query = request.GET.get("q", "").strip()[:MAX_QUERY_CHARS]
    context = {"query": query, "max_upload_mb": settings.MAX_UPLOAD_MB, **_documents_context()}
    if query:
        try:
            context["hits"] = search(query)
        except Exception:
            log.exception("search failed")
            messages.error(request, "Qidiruvda xato yuz berdi. Keyinroq qayta urinib ko'ring.")
            context["hits"] = []
        context["searched"] = True
        hits = context["hits"]
        context["weak"] = bool(hits) and hits[0].similarity < settings.WEAK_MATCH_PERCENT
        context["weak_percent"] = settings.WEAK_MATCH_PERCENT
    return render(request, "search/index.html", context)


@require_GET
def documents_partial(request):
    """Only the document list: the page polls this while files are being processed."""
    return render(request, "search/_documents.html", _documents_context())


@require_POST
def upload(request):
    files = request.FILES.getlist("files")
    if not files:
        messages.error(request, "Fayl tanlanmadi.")
        return redirect("index")

    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    added = 0
    for f in files:
        if not f.name.lower().endswith(".pdf"):
            messages.error(request, f"«{f.name}»: faqat PDF fayllar qabul qilinadi.")
        elif f.size > limit:
            messages.error(request, f"«{f.name}»: fayl {settings.MAX_UPLOAD_MB} MB dan katta.")
        elif f.read(5) != b"%PDF-":
            messages.error(request, f"«{f.name}»: bu haqiqiy PDF fayl emas.")
        else:
            f.seek(0)
            Document.objects.create(name=f.name, file=f)
            added += 1
    if added:
        messages.success(request, f"{added} ta fayl yuklandi. Qayta ishlash tugagach, «Tayyor» bo'ladi.")
    return redirect("index")


@require_POST
def delete(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    name = doc.name
    doc.file.delete(save=False)
    doc.delete()  # chunks go with it (ON DELETE CASCADE)
    messages.success(request, f"«{name}» o'chirildi.")
    return redirect("index")


@require_GET
def pdf_file(request, pk):
    """Serve the PDF so a result can link to it (browsers honour #page=N)."""
    doc = get_object_or_404(Document, pk=pk)
    try:
        handle = doc.file.open("rb")
    except FileNotFoundError:
        raise Http404("Fayl topilmadi")
    return FileResponse(handle, content_type="application/pdf", filename=doc.name)
