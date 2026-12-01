import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from onboarding.forms import EmployeeForm, PaymentForm
from onboarding.models import Employee, FamilyMember, PaymentAccount, ReviewEvent
from onboarding.supplemental_forms import FamilyMemberForm, SupplementalForm


class Command(BaseCommand):
    help = "Añade dos colaboradores ficticios para demostración: Planilla y Temporal."

    @transaction.atomic
    def handle(self, *args, **options):
        source = Path(__file__).resolve().parents[2] / "data" / "demo.json"
        records = json.loads(source.read_text(encoding="utf-8"))
        created = 0
        for record in records:
            # IDs reservados para la demo: repetir el comando conserva las ediciones de RR. HH.
            if Employee.objects.filter(pk=record["id"]).exists():
                continue
            employee = Employee(
                id=record["id"],
                registration_type=record["registration_type"],
                form_version=2,
                review_note="DEMO: datos ficticios para demostración.",
            )
            employee_form = EmployeeForm(record["employee"], instance=employee)
            self.validate(employee_form)
            if not employee.is_temporary:
                supplemental_form = SupplementalForm(record["supplemental"], instance=employee)
                self.validate(supplemental_form)
            employee.save()

            salary = PaymentAccount(employee=employee, kind=PaymentAccount.Kind.SALARY)
            salary_form = PaymentForm(record["salary"], instance=salary)
            self.validate(salary_form)
            salary_form.save()
            for data in record.get("family", []):
                family_form = FamilyMemberForm(data, instance=FamilyMember(employee=employee))
                self.validate(family_form)
                family_form.save()
            ReviewEvent.objects.create(employee=employee, action="carga de demostración")
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Demo lista: {created} colaboradores creados; {len(records) - created} ya existentes."
        ))

    def validate(self, form):
        if not form.is_valid():
            raise CommandError(
                f"No se pudo cargar la demo ({form.__class__.__name__}): {form.errors.as_json()}. "
                "Compruebe los datos y ejecute seed_catalogs si faltan catálogos. "
                "No se ha guardado ningún cambio."
            )
