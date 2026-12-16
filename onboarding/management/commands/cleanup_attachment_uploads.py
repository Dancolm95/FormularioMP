import re
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from onboarding.attachment_storage import ATTACHMENTS_PREFIX, AttachmentServiceUnavailable, AttachmentStore, S3_ERRORS
from onboarding.models import ApplicantAttachment


UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UPLOAD_KEY = re.compile(rf"{ATTACHMENTS_PREFIX}{UUID_PATTERN}/{UUID_PATTERN}")


class Command(BaseCommand):
    help = "Revisa cargas de postulantes con más de 24 horas que no tienen referencia en PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Elimina los objetos huérfanos detectados.")

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(hours=24)
        count = 0
        try:
            store = AttachmentStore()
            pages = store.client.get_paginator("list_objects_v2").paginate(Bucket=store.bucket, Prefix=ATTACHMENTS_PREFIX)
            for page in pages:
                candidates = {
                    item["Key"] for item in page.get("Contents", [])
                    if item["LastModified"] < cutoff and UPLOAD_KEY.fullmatch(item["Key"])
                }
                referenced = set(ApplicantAttachment.objects.filter(object_key__in=candidates).values_list("object_key", flat=True))
                for orphan in sorted(candidates - referenced):
                    if options["apply"]:
                        store.client.delete_object(Bucket=store.bucket, Key=orphan)
                    count += 1
        except (AttachmentServiceUnavailable, DatabaseError, *S3_ERRORS) as error:
            raise CommandError(f"No se completó la revisión de cargas ({type(error).__name__}).") from None
        action = "eliminadas" if options["apply"] else "detectadas en simulación"
        self.stdout.write(f"Cargas huérfanas {action}: {count}.")
