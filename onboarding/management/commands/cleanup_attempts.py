from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from onboarding.models import RateLimitAttempt


class Command(BaseCommand):
    help = "Elimina los registros de limitación de intentos de más de un día."

    def handle(self, *args, **options):
        count, _ = RateLimitAttempt.objects.filter(
            created_at__lt=timezone.now() - timedelta(days=1)
        ).delete()
        self.stdout.write(self.style.SUCCESS(f"Eliminados {count} intentos antiguos."))
