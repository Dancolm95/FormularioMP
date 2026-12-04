import io
from datetime import date

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from onboarding.exporting import build_export
from onboarding.models import Employee, FamilyMember, PaymentAccount, ReviewEvent


class SeedDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogs", stdout=io.StringIO())

    def seed(self):
        call_command("seed_demo", stdout=io.StringIO())

    def test_demo_is_available_in_hr_and_separate_exports(self):
        self.seed()
        self.assertEqual(Employee.objects.count(), 2)
        planilla = Employee.objects.get(registration_type=Employee.RegistrationType.PLANILLA)
        temporal = Employee.objects.get(registration_type=Employee.RegistrationType.TEMPORAL)
        self.assertEqual(planilla.form_version, 2)
        self.assertEqual(planilla.family_members.count(), 1)
        self.assertTrue(planilla.cuspp)
        self.assertTrue(planilla.pension_commission)
        self.assertEqual(planilla.fixed_expenses + planilla.variable_expenses, 100)
        self.assertIsNone(temporal.disability)
        self.assertIsNone(temporal.has_conditions)
        self.assertFalse(temporal.family_members.exists())
        staff = get_user_model().objects.create_user(username="demo_reviewer", is_staff=True)
        self.client.force_login(staff)
        response = self.client.get(reverse("rrhh_list"))
        for employee in (planilla, temporal):
            self.assertContains(response, employee.full_name)
            self.assertEqual(employee.status, Employee.Status.PENDING)
            self.assertIn("DEMO", employee.review_note)
            self.assertEqual(employee.events.get().action, "carga de demostración")
            salary = employee.accounts.get()
            self.assertEqual(salary.kind, PaymentAccount.Kind.SALARY)
            self.assertTrue(salary.account_number.startswith("00"))
            for page in ("rrhh_detail", "rrhh_edit"):
                self.assertEqual(self.client.get(reverse(page, args=[employee.pk])).status_code, 200)
            workbook = load_workbook(io.BytesIO(build_export(employee.registration_type, [employee])))
            rows = list(workbook["Colaboradores"].values)
            self.assertEqual(len(rows), 2)
            self.assertIn(employee.document_number, rows[1])
            self.assertEqual(len(workbook.sheetnames), 2 if employee.is_temporary else 7)
            result = self.client.post(reverse("rrhh_status", args=[employee.pk]), {
                "status": Employee.Status.APPROVED,
                "note": "Demostración revisada",
            })
            self.assertEqual(result.status_code, 302)
            employee.refresh_from_db()
            self.assertEqual(employee.status, Employee.Status.APPROVED)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_repeating_preserves_hr_edits_and_related_rows(self):
        self.seed()
        employee = Employee.objects.get(document_number="00000001")
        employee.review_note = "Revisado durante la presentación"
        employee.address = "Dirección corregida 789"
        employee.save()
        salary = employee.accounts.get()
        salary.account_number = "000999999999"
        salary.save()
        self.seed()
        employee.refresh_from_db()
        self.assertEqual(employee.review_note, "Revisado durante la presentación")
        self.assertEqual(employee.address, "Dirección corregida 789")
        self.assertEqual(employee.accounts.get().account_number, "000999999999")
        self.assertEqual(Employee.objects.count(), 2)
        self.assertEqual(PaymentAccount.objects.count(), 2)
        self.assertEqual(FamilyMember.objects.count(), 1)
        self.assertEqual(ReviewEvent.objects.count(), 2)

    def test_conflict_on_second_employee_rolls_back_entire_load(self):
        existing = Employee.objects.create(
            document_type="DNI", document_number="88888888", birth_date=date(1990, 1, 1),
            phone="900000002", email="existing@example.test",
        )
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(list(Employee.objects.values_list("pk", flat=True)), [existing.pk])
        self.assertFalse(PaymentAccount.objects.exists())
        self.assertFalse(FamilyMember.objects.exists())
        self.assertFalse(ReviewEvent.objects.exists())
