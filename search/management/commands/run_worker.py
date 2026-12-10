import logging
import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from search import embeddings
from search.ingest import run_one
from search.models import Document

log = logging.getLogger(__name__)

# A document stuck in "processing" this long means the worker died mid-file.
STALE_AFTER = timedelta(minutes=15)


class Command(BaseCommand):
    help = "Background worker: indexes uploaded PDFs one by one."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="drain the queue and exit")

    def handle(self, *args, **options):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
        self._requeue_stale()
        self.stdout.write("Model yuklanmoqda...")
        embeddings.warm_up()
        self.stdout.write("Worker tayyor.")
        while True:
            close_old_connections()  # survive a database restart
            if run_one():
                continue
            if options["once"]:
                return
            self._requeue_stale()
            time.sleep(settings.WORKER_POLL_SECONDS)

    def _requeue_stale(self):
        cutoff = timezone.now() - STALE_AFTER
        n = Document.objects.filter(
            status=Document.Status.PROCESSING, processing_started_at__lt=cutoff
        ).update(status=Document.Status.PENDING)
        if n:
            log.warning("requeued %d stale document(s)", n)
