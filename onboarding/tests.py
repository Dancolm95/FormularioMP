import io
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .exporting import safe_excel
from .models import CatalogOption, Employee, Location, ReviewEvent


class RegistrationFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        choices = {
            "document_type": ["DNI"],
            "sex": ["Masculino", "Femenino"],
            "nationality": ["Peruana"],
            "marital_status": ["Soltero"],
            "health_plan": ["EsSalud"],
            "pension_regime": ["AFP Integra"],
            "pension_commission": ["Flujo"],
            "uniform_alpha": ["M"],
            "uniform_pants": ["32"],
            "uniform_shoes": ["40"],
            "bank": ["Banco de prueba"],
            "account_type": ["Cuenta de Ahorros"],
            "currency": ["Soles"],
            "relationship": ["HIJO MENOR DE EDAD"],
            "supporting_document": ["ACTA DE NACIMIENTO"],
        }
        CatalogOption.objects.bulk_create(
            [
                CatalogOption(category=category, label=label)
                for category, labels in choices.items()
                for label in labels
            ]
        )
        Location.objects.create(department="LIMA", province="LIMA", district="LIMA")
        cls.staff = get_user_model().objects.create_user(
            username="rrhh", password="ContraseñaLarga123!", is_staff=True
        )

    def payload(self, with_dependent=False):
        data = {
            "emp-document_type": "DNI",
            "emp-document_number": "12345678",
            "emp-paternal_surname": "PEREZ",
            "emp-maternal_surname": "ROJAS",
            "emp-given_names": "ANA MARIA",
            "emp-sex": "Femenino",
            "emp-nationality": "Peruana",
            "emp-birth_date": "1995-02-10",
            "emp-marital_status": "Soltero",
            "emp-phone": "999888777",
            "emp-email": "ana@example.test",
            "emp-education_level": "",
            "emp-career": "",
            "emp-institution": "",
            "emp-training_center_type": "",
            "emp-graduation_year": "",
            "emp-health_plan": "EsSalud",
            "emp-pension_regime": "AFP Integra",
            "emp-pension_commission": "",
            "emp-cuspp": "",
            "emp-essalud_vida": "false",
            "emp-disability": "false",
            "emp-department": "LIMA",
            "emp-province": "LIMA",
            "emp-district": "LIMA",
            "emp-address": "AV PRUEBA 123",
            "emp-address_reference": "",
            "emp-shirt_size": "M",
            "emp-jacket_size": "M",
            "emp-glove_size": "M",
            "emp-pants_size": "32",
            "emp-shoe_size": "40",
            "emp-emergency_name": "JUAN PEREZ",
            "emp-emergency_relationship": "Padre",
            "emp-emergency_phone": "988777666",
            "salary-bank": "Banco de prueba",
            "salary-account_type": "Cuenta de Ahorros",
            "salary-account_number": "001234567890",
            "salary-cci": "12345678901234567890",
            "salary-currency": "Soles",
            "cts-bank": "",
            "cts-account_type": "",
            "cts-account_number": "",
            "cts-cci": "",
            "cts-currency": "",
            "dep-TOTAL_FORMS": "1" if with_dependent else "0",
            "dep-INITIAL_FORMS": "0",
            "dep-MIN_NUM_FORMS": "0",
            "dep-MAX_NUM_FORMS": "1000",
        }
        if with_dependent:
            data.update(
                {
                    "dep-0-document_type": "DNI",
                    "dep-0-document_number": "87654321",
                    "dep-0-paternal_surname": "PEREZ",
                    "dep-0-maternal_surname": "",
                    "dep-0-given_names": "LUIS",
                    "dep-0-sex": "Masculino",
                    "dep-0-nationality": "Peruana",
                    "dep-0-birth_date": "2018-03-12",
                    "dep-0-relationship": "HIJO MENOR DE EDAD",
                    "dep-0-supporting_document": "ACTA DE NACIMIENTO",
                    "dep-0-health_plan": "EsSalud",
                    "dep-0-disability": "false",
                    "dep-0-department": "LIMA",
                    "dep-0-province": "LIMA",
                    "dep-0-district": "LIMA",
                    "dep-0-address": "AV PRUEBA 123",
                    "dep-0-address_reference": "",
                }
            )
        return data

    def create_registration(self, with_dependent=False):
        response = self.client.post(reverse("register"), self.payload(with_dependent))
        self.assertEqual(
            response.status_code,
            302,
            response.context and response.context["employee_form"].errors,
        )
        return Employee.objects.get(document_number="12345678")

    def test_public_registration_with_salary_and_optional_dependent(self):
        self.assertEqual(self.client.get(reverse("register")).status_code, 200)
        person = self.create_registration(with_dependent=True)
        self.assertEqual(person.status, Employee.Status.PENDING)
        self.assertEqual(person.full_name, "PEREZ ROJAS ANA MARIA")
        self.assertEqual(person.accounts.count(), 1)
        self.assertEqual(person.accounts.get().account_number, "001234567890")
        self.assertEqual(person.dependents.count(), 1)
        self.assertEqual(ReviewEvent.objects.filter(employee=person).count(), 1)

    def test_public_and_hr_navigation_are_separate(self):
        person = self.create_registration()
        self.client.force_login(self.staff)
        for name in ("register", "thanks"):
            response = self.client.get(reverse(name))
            self.assertNotContains(response, 'href="/rrhh/')
            self.assertNotContains(response, 'action="/rrhh/')
        for name, args in (
            ("rrhh_list", []),
            ("rrhh_detail", [person.pk]),
            ("rrhh_edit", [person.pk]),
        ):
            response = self.client.get(reverse(name, args=args))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, 'href="/registro/')
            self.assertNotContains(response, 'href="/"')
            self.assertContains(response, 'href="/rrhh/"')
        self.client.logout()
        response = self.client.get(reverse("rrhh_login"))
        self.assertNotContains(response, 'href="/registro/')
        self.assertNotContains(response, 'href="/"')

    def test_hr_routes_require_staff_access(self):
        person = self.create_registration()
        ordinary_user = get_user_model().objects.create_user(username="colaborador")
        for user in (None, ordinary_user):
            if user:
                self.client.force_login(user)
            for name, args, method in (
                ("rrhh_list", [], "get"),
                ("rrhh_detail", [person.pk], "get"),
                ("rrhh_edit", [person.pk], "get"),
                ("rrhh_edit", [person.pk], "post"),
                ("rrhh_status", [person.pk], "post"),
                ("export_xlsx", [], "get"),
            ):
                response = getattr(self.client, method)(reverse(name, args=args))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("rrhh_login")))

    def test_multiple_dependents_and_visible_hr_pages(self):
        data = self.payload(with_dependent=True)
        data["dep-TOTAL_FORMS"] = "2"
        for key, value in list(data.items()):
            if key.startswith("dep-0-"):
                data[key.replace("dep-0-", "dep-1-")] = value
        data["dep-1-document_number"] = "87654322"
        data["dep-1-given_names"] = "MARTA"
        response = self.client.post(reverse("register"), data)
        self.assertEqual(
            response.status_code,
            302,
            response.context and response.context["dependents"].errors,
        )
        person = Employee.objects.get(document_number="12345678")
        self.assertEqual(person.dependents.count(), 2)
        self.client.force_login(self.staff)
        self.assertContains(
            self.client.get(reverse("rrhh_list")), "PEREZ ROJAS ANA MARIA"
        )
        self.assertContains(
            self.client.get(reverse("rrhh_detail", args=[person.pk])), "MARTA"
        )
        self.assertEqual(
            self.client.get(reverse("rrhh_edit", args=[person.pk])).status_code, 200
        )

    def test_required_payment_and_duplicate_document(self):
        data = self.payload()
        data["salary-cci"] = ""
        response = self.client.post(reverse("register"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Complete este dato de la cuenta")
        self.assertEqual(Employee.objects.count(), 0)
        self.create_registration()
        response = self.client.post(reverse("register"), self.payload())
        self.assertEqual(response.status_code, 400)
        self.assertContains(
            response, "No fue posible registrar estos datos", status_code=400
        )
        self.assertEqual(Employee.objects.count(), 1)

    def test_cts_is_optional_but_partial_cts_is_rejected(self):
        data = self.payload()
        data["cts-bank"] = "Banco de prueba"
        response = self.client.post(reverse("register"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Complete este dato de la cuenta")
        self.assertEqual(Employee.objects.count(), 0)
        data.update(
            {
                "cts-account_type": "Cuenta de Ahorros",
                "cts-account_number": "009876543210",
                "cts-cci": "09876543210987654321",
                "cts-currency": "Soles",
            }
        )
        self.assertEqual(self.client.post(reverse("register"), data).status_code, 302)
        self.assertEqual(Employee.objects.get().accounts.count(), 2)

    def test_review_approval_requires_afp_details_then_exports_all_statuses(self):
        person = self.create_registration()
        self.assertEqual(self.client.get(reverse("rrhh_list")).status_code, 302)
        self.assertEqual(self.client.get(reverse("export_xlsx")).status_code, 302)
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("rrhh_status", args=[person.pk]), {"status": "aprobado", "note": ""}
        )
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.PENDING)
        self.assertEqual(response.status_code, 302)
        person.cuspp = "CUSPP12345"
        person.pension_commission = "Flujo"
        person.save()
        self.client.post(
            reverse("rrhh_status", args=[person.pk]),
            {"status": "aprobado", "note": "Validado"},
        )
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.APPROVED)
        second = self.payload()
        second["emp-document_number"] = "23456789"
        second["emp-given_names"] = "LUISA"
        self.assertEqual(self.client.post(reverse("register"), second).status_code, 302)
        other = Employee.objects.get(document_number="23456789")
        self.client.post(
            reverse("rrhh_status", args=[other.pk]),
            {"status": "observado", "note": "Verificar cuenta"},
        )
        response = self.client.get(reverse("export_xlsx"))
        self.assertEqual(response.status_code, 200)
        book = load_workbook(io.BytesIO(response.content), read_only=True)
        self.assertEqual(
            book.sheetnames, ["Colaboradores", "Cuentas", "Derechohabientes"]
        )
        self.assertEqual(book["Colaboradores"]["B2"].value, "aprobado")
        self.assertEqual(book["Cuentas"]["G2"].value, "001234567890")
        self.assertEqual(book["Cuentas"]["H2"].value, "12345678901234567890")
        self.assertEqual(book["Cuentas"]["C2"].value, "aprobado")
        self.assertEqual(book["Colaboradores"]["B3"].value, "observado")
        self.assertEqual(book["Cuentas"]["C3"].value, "observado")

    def test_session_absolute_and_idle_expiry(self):
        self.client.force_login(self.staff)
        session = self.client.session
        now = 2000000000
        session["hr_login_at"] = now - 12 * 3600 - 1
        session["hr_last_seen"] = now
        session.save()
        with patch("onboarding.middleware.time.time", return_value=now):
            response = self.client.get(reverse("rrhh_list"))
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.staff)
        session = self.client.session
        session["hr_login_at"] = now
        session["hr_last_seen"] = now - 30 * 60 - 1
        session.save()
        with patch("onboarding.middleware.time.time", return_value=now):
            response = self.client.get(reverse("rrhh_list"))
        self.assertEqual(response.status_code, 302)

    def test_hr_login_and_logout(self):
        response = self.client.post(
            reverse("rrhh_login"),
            {"username": "rrhh", "password": "ContraseñaLarga123!"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(reverse("rrhh_list")).status_code, 200)
        self.assertEqual(self.client.post(reverse("rrhh_logout")).status_code, 302)
        self.assertEqual(self.client.get(reverse("rrhh_list")).status_code, 302)

    def test_hr_edit_records_changes_and_preserves_approved_afp_requirement(self):
        person = self.create_registration()
        person.cuspp = "CUSPP12345"
        person.pension_commission = "Flujo"
        person.status = Employee.Status.APPROVED
        person.save()
        self.client.force_login(self.staff)
        data = self.payload()
        data["emp-cuspp"] = "CUSPP12345"
        data["emp-pension_commission"] = "Flujo"
        data["emp-phone"] = "977665544"
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.phone, "977665544")
        event = ReviewEvent.objects.get(employee=person, action="edición")
        self.assertEqual(
            event.changes["phone"], {"antes": "999888777", "después": "977665544"}
        )
        data["emp-cuspp"] = ""
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Un registro aprobado necesita este dato AFP")
        person.refresh_from_db()
        self.assertEqual(person.cuspp, "CUSPP12345")

    def test_public_attempt_limit(self):
        data = self.payload()
        data["salary-cci"] = ""
        for _ in range(10):
            self.assertEqual(
                self.client.post(reverse("register"), data).status_code, 200
            )
        self.assertEqual(self.client.post(reverse("register"), data).status_code, 429)

    def test_excel_text_cannot_be_interpreted_as_formula(self):
        self.assertEqual(
            safe_excel('=HYPERLINK("https://example.test")'),
            '\'=HYPERLINK("https://example.test")',
        )
