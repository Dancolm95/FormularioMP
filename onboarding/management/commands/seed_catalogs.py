import json
from pathlib import Path

from django.core.management.base import BaseCommand

from onboarding.models import CatalogOption, Location
from onboarding.supplemental import CATALOGS


class Command(BaseCommand):
    help = "Carga los catálogos y ubicaciones del Excel de referencia y de los apartados familiares y sociales."

    def handle(self, *args, **options):
        source = Path(__file__).resolve().parents[2] / "data" / "catalogs.json"
        data = json.loads(source.read_text(encoding="utf-8"))
        catalog_count = 0
        for category, labels in {**data["catalogs"], **CATALOGS}.items():
            CatalogOption.objects.filter(category=category).exclude(
                label__in=labels
            ).update(active=False)
            for index, label in enumerate(labels):
                CatalogOption.objects.update_or_create(
                    category=category,
                    label=label,
                    defaults={"active": True, "order": index},
                )
                catalog_count += 1
        location_rows = [Location(**item) for item in data["locations"]]
        Location.objects.bulk_create(location_rows, ignore_conflicts=True)
        self.stdout.write(
            self.style.SUCCESS(
                f"Catálogos listos: {catalog_count} opciones y {len(location_rows)} ubicaciones."
            )
        )
