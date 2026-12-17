import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from openpyxl import load_workbook

from .exporting import safe_excel
from .models import CatalogOption, Employee, Location, ReviewEvent, FamilyMember
from .supplemental import CATALOGS, FIELDS
from .supplemental_forms import SupplementalForm, FamilyMemberFormSet
from .test_attachment_helpers import RegistrationUploadsMixin


class RegistrationFlowTests(RegistrationUploadsMixin, TestCase):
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
        }
        choices.update(CATALOGS)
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

    def payload(self):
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
        }
        data.update({
            "supp-register_family": "false", "supp-has_conditions": "false", "supp-has_allergies": "false",
            "supp-has_infections": "false", "supp-has_operations": "false", "supp-has_treatment": "false",
            "supp-blood_group": "No lo sé", "supp-housing_type": "Propia", "supp-housing_zone": "Barrio",
            "supp-housing_services": ["Agua", "Luz"], "supp-housing_materials": ["Ladrillo"],
            "supp-community_problems": ["No lo sé"], "supp-income_contributors": ["Usted"],
            "supp-business_income": "false", "supp-fixed_expenses": "70", "supp-variable_expenses": "30",
            "supp-social_club": "false", "supp-sports_club": "false", "supp-political_group": "false",
            "supp-community_role": "false", "supp-leisure_activities": "Lectura",
            "family-TOTAL_FORMS": "0", "family-INITIAL_FORMS": "0",
            "family-MIN_NUM_FORMS": "0", "family-MAX_NUM_FORMS": "100",
        })
        return data

    def test_paged_selection_and_export_validation(self):
        from copy import copy
        from uuid import uuid4

        from django.test import Client

        original = self.create_registration()
        rows = []
        for i in range(200):
            row = copy(original)
            row.pk = uuid4()
            row.document_number = f"{i:08d}"
            row.phone = f"900{i:06d}"
            row.email = f"row{i}@example.test"
            row.registration_type = "temporal" if i % 2 else "planilla"
            rows.append(row)
        Employee.objects.bulk_create(rows)
        self.client.force_login(self.staff)
        url = reverse("rrhh_list")
        filters = {"q": original.paternal_surname, "estado": original.status}
        first = self.client.get(url, filters)
        self.assertContains(first, 'name="ids"', count=200)
        self.assertContains(first, "page=2")
        self.assertNotContains(first, str(original.pk))
        second = self.client.get(url, {**filters, "page": 2})
        self.assertContains(second, 'name="ids"', count=1)
        self.assertContains(second, str(original.pk))
        planilla = self.client.get(url, {**filters, "tipo": "planilla"})
        self.assertEqual(planilla.context["total"], 101)
        self.assertContains(planilla, 'name="ids"', count=101)
        self.assertContains(planilla, 'value="planilla" selected')
        temporal = self.client.get(url, {"tipo": "temporal", "q": "row1@"})
        self.assertEqual(temporal.context["total"], 0)
        self.assertContains(temporal, "No se encontraron registros.")
        document = self.client.get(url, {"tipo": "temporal", "q": rows[1].document_number})
        self.assertEqual(document.context["total"], 1)
        self.assertContains(document, str(rows[1].pk))
        self.assertNotContains(document, str(rows[0].pk))

        for route, chosen in [
            ("export_xlsx", rows[:4:2]),
            ("export_temporary_xlsx", rows[1:6:2]),
        ]:
            ids = [str(row.pk) for row in chosen]
            response = self.client.post(reverse(route), {"ids": ids[::-1]})
            book = load_workbook(io.BytesIO(response.content), read_only=True)
            self.assertEqual([r[0] for r in list(book["Colaboradores"].values)[1:]], ids)
            book.close()

        export = reverse("export_xlsx")
        for ids in ([], ["bad"], [uuid4()], [original.pk, rows[1].pk],
                    [original.pk] * 2, [original.pk] * 201):
            self.assertRedirects(self.client.post(export, {"ids": ids}), url,
                                 fetch_redirect_response=False)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.staff)
        self.assertEqual(protected.post(export, {"ids": original.pk}).status_code, 403)

    def create_registration(self):
        response = self.post_registration(self.payload())
        self.assertEqual(
            response.status_code,
            302,
            response.context and response.context["employee_form"].errors,
        )
        return Employee.objects.get(document_number="12345678")

    def test_public_registration_with_salary(self):
        self.assertEqual(self.client.get(reverse("register")).status_code, 200)
        person = self.create_registration()
        self.assertEqual(person.status, Employee.Status.PENDING)
        self.assertEqual(person.full_name, "PEREZ ROJAS ANA MARIA")
        self.assertEqual(person.accounts.count(), 1)
        self.assertEqual(person.accounts.get().account_number, "001234567890")
        self.assertEqual(ReviewEvent.objects.filter(employee=person).count(), 1)

    def test_registration_and_hr_pages_exclude_dependents_and_keep_family(self):
        person = self.create_registration()
        self.client.force_login(self.staff)
        for name, args in (
            ("register", []), ("rrhh_list", []),
            ("rrhh_detail", [person.pk]), ("rrhh_edit", [person.pk]),
        ):
            with self.subTest(page=name):
                response = self.client.get(reverse(name, args=args))
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("derechohabiente", response.content.decode().lower())
                self.assertNotContains(response, 'name="dep-')
                self.assertIsNone(response.context.get("dependents"))
                if name in ("register", "rrhh_edit"):
                    self.assertContains(response, "Datos familiares")
                    self.assertContains(response, 'id="add-family"')
                    self.assertContains(response, 'class="family-card"')

    def test_legacy_dependent_post_fields_are_ignored_in_registration_and_edit(self):
        data = self.payload()
        data.update({
            "dep-TOTAL_FORMS": "1", "dep-INITIAL_FORMS": "1",
            "dep-0-id": "invalid-old-id", "dep-0-document_number": "invalid",
            "dep-0-given_names": "OLD DEPENDENT DATA", "dep-0-birth_date": "invalid",
        })
        self.assertEqual(self.post_registration(data).status_code, 302)
        person = Employee.objects.get()
        self.assertEqual(person.accounts.count(), 1)
        self.assertFalse(person.family_members.exists())
        self.client.force_login(self.staff)
        data["emp-address"] = "CALLE ACTUALIZADA 456"
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.address, "CALLE ACTUALIZADA 456")
        changes = person.events.get(action="edición").changes
        self.assertNotIn("dependents", changes)
        self.assertEqual(changes["address"]["después"], person.address)
        self.assertNotContains(self.client.get(reverse("rrhh_detail", args=[person.pk])), "OLD DEPENDENT DATA")

    def test_incomplete_registration_shows_summary_and_preserves_data(self):
        data = self.payload()
        data.update({
            "emp-email": "", "salary-cci": "", "cts-bank": "Banco de prueba",
            "supp-leisure_activities": "",
        })
        response = self.post_registration(data)
        self.assertContains(response, "No se envió el registro.")
        for target in ("emp-email", "salary-cci", "supp-leisure_activities"):
            self.assertContains(response, f'href="#id_{target}"')
        self.assertContains(response, 'value="ANA MARIA"')
        self.assertFalse(Employee.objects.exists())
        self.assertFalse(ReviewEvent.objects.exists())

    def test_empty_registration_is_rejected_with_visible_summary(self):
        response = self.client.post(reverse("register"), {})
        self.assertContains(response, "No se envió el registro.")
        self.assertContains(response, 'href="#id_emp-document_number"')
        self.assertFalse(Employee.objects.exists())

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

    def test_required_payment_and_duplicate_document(self):
        data = self.payload()
        data["salary-cci"] = ""
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Complete este dato de la cuenta")
        self.assertEqual(Employee.objects.count(), 0)
        self.create_registration()
        with self.assertLogs("onboarding.views", level="WARNING") as logs:
            response = self.post_registration(self.payload())
        self.assertEqual(response.status_code, 400)
        self.assertContains(
            response, "Este número de documento ya está registrado", status_code=400
        )
        self.assertContains(response, 'href="#id_emp-document_number"', status_code=400)
        self.assertContains(response, 'value="ANA MARIA"', status_code=400)
        self.assertContains(response, "Vuelva a seleccionar los archivos", status_code=400)
        self.assertIn("motivo=datos_duplicados", logs.output[0])
        self.assertNotIn("12345678", logs.output[0])
        self.assertEqual(Employee.objects.count(), 1)

    def test_public_rejects_duplicate_personal_phone_and_email(self):
        self.create_registration()
        phone_duplicate = self.payload()
        phone_duplicate.update({
            "emp-document_number": "23456789",
            "emp-phone": "999 888 777",
            "emp-email": "otra@example.test",
        })
        response = self.post_registration(phone_duplicate)
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Este teléfono personal ya está registrado", status_code=400)

        email_duplicate = self.payload()
        email_duplicate.update({
            "emp-document_number": "23456789",
            "emp-phone": "977665544",
            "emp-email": "ANA@EXAMPLE.TEST",
        })
        response = self.post_registration(email_duplicate)
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Este correo personal ya está registrado", status_code=400)
        self.assertEqual(Employee.objects.count(), 1)

    def test_hr_cannot_assign_another_persons_phone_or_email(self):
        self.create_registration()
        second = self.payload()
        second.update({
            "emp-document_number": "23456789",
            "emp-phone": "977665544",
            "emp-email": "otra@example.test",
        })
        self.assertEqual(self.post_registration(second).status_code, 302)
        other = Employee.objects.get(document_number="23456789")
        self.client.force_login(self.staff)

        edit = self.payload()
        edit.update({
            "emp-document_number": "23456789",
            "emp-phone": "999 888 777",
            "emp-email": "ANA@EXAMPLE.TEST",
        })
        response = self.client.post(reverse("rrhh_edit", args=[other.pk]), edit)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Este teléfono personal ya está registrado")
        self.assertContains(response, "Este correo personal ya está registrado")
        other.refresh_from_db()
        self.assertEqual(other.phone, "977665544")
        self.assertEqual(other.email, "otra@example.test")

    def test_public_registration_omits_health_details_and_cts(self):
        response = self.client.get(reverse("register"))
        self.assertContains(response, 'name="emp-pension_regime"')
        for field in ("health_plan", "pension_commission", "cuspp", "essalud_vida"):
            self.assertNotContains(response, f'name="emp-{field}"')
        self.assertNotContains(response, "Cuenta CTS")
        data = self.payload()
        for key in list(data):
            if key.startswith("cts-") or key in (
                "emp-health_plan", "emp-pension_commission", "emp-cuspp", "emp-essalud_vida"
            ):
                del data[key]
        # Stale forms or manually supplied CTS data must not create an account.
        data["cts-bank"] = "Banco de prueba"
        data["emp-essalud_vida"] = "true"
        response = self.post_registration(data)
        self.assertRedirects(response, reverse("thanks"))
        person = Employee.objects.get()
        self.assertEqual(person.accounts.count(), 1)
        self.assertEqual(person.accounts.get().kind, "SALARIO")
        self.assertEqual(person.health_plan, "")
        self.assertIsNone(person.essalud_vida)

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
        second["emp-phone"] = "977665544"
        second["emp-email"] = "luisa@example.test"
        self.assertEqual(self.post_registration(second).status_code, 302)
        other = Employee.objects.get(document_number="23456789")
        self.client.post(
            reverse("rrhh_status", args=[other.pk]),
            {"status": "observado", "note": "Verificar cuenta"},
        )
        response = self.client.post(reverse("export_xlsx"), {"ids": [other.pk, person.pk]})
        self.assertEqual(response.status_code, 200)
        book = load_workbook(io.BytesIO(response.content), read_only=True)
        self.assertEqual(
            book.sheetnames, ["Colaboradores", "Cuentas", "Familiares", "Salud", "Vivienda y comunidad", "Economía", "Relaciones sociales"]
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
                self.post_registration(data).status_code, 200
            )
        self.assertEqual(self.post_registration(data).status_code, 429)

    def test_status_and_note_roll_back_if_audit_fails(self):
        person = self.create_registration()
        original_updated_at = person.updated_at
        self.client.force_login(self.staff)
        with patch("onboarding.views.ReviewEvent.objects.create", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaisesMessage(RuntimeError, "audit unavailable"):
                self.client.post(reverse("rrhh_status", args=[person.pk]), {
                    "status": "observado", "note": "Verificar domicilio",
                })
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.PENDING)
        self.assertEqual(person.review_note, "")
        self.assertIsNone(person.approved_at)
        self.assertEqual(person.updated_at, original_updated_at)
        self.assertFalse(person.events.filter(action="cambio de estado").exists())

    def test_approval_rolls_back_if_audit_fails(self):
        person = self.create_registration()
        person.cuspp = "CUSPP12345"
        person.pension_commission = "Flujo"
        person.save()
        self.client.force_login(self.staff)
        with patch("onboarding.views.ReviewEvent.objects.create", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse("rrhh_status", args=[person.pk]), {
                    "status": "aprobado", "note": "Validado",
                })
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.PENDING)
        self.assertIsNone(person.approved_at)
        self.assertEqual(person.review_note, "")

    def test_excel_text_cannot_be_interpreted_as_formula(self):
        self.assertEqual(
            safe_excel('=HYPERLINK("https://example.test")'),
            '\'=HYPERLINK("https://example.test")',
        )


    def supplemental(self, overrides=None, employee=None):
        data = self.payload()
        data.update(overrides or {})
        return SupplementalForm(data, instance=employee or Employee(form_version=2), prefix="supp")

    def test_supplemental_required_and_no_preselected_answers(self):
        form = SupplementalForm(instance=Employee(form_version=2), prefix="supp")
        for name, _, kind in FIELDS:
            if kind == "bool":
                self.assertIsNone(form[name].value())
        response = self.client.get(reverse("register"))
        self.assertContains(response, "Datos familiares")
        self.assertContains(response, "Datos de salud")
        self.assertNotContains(response, "Guardería")
        self.assertNotContains(response, "DECLARACIÓN DE INFORMACIÓN")
        form = self.supplemental({"supp-political_group": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("political_group", form.errors)

    def test_boot_size_label_and_optional_blood_group(self):
        response = self.client.get(reverse("register"))
        self.assertContains(response, "Talla de botas")
        self.assertContains(response, "Grupo sanguíneo")
        self.assertNotContains(response, "Grupo sanguíneo y factor Rh")
        self.assertFalse(response.context["supplemental_form"].fields["blood_group"].required)

        data = self.payload()
        data.pop("supp-blood_group")
        self.assertRedirects(self.post_registration(data), reverse("thanks"))
        person = Employee.objects.get()
        self.assertEqual(person.blood_group, "")

        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("rrhh_detail", args=[person.pk])), "Grupo sanguíneo")
        book = load_workbook(
            io.BytesIO(self.client.post(reverse("export_xlsx"), {"ids": person.pk}).content), read_only=True
        )
        self.assertIn("Talla botas", next(book["Colaboradores"].values))
        self.assertIn("Grupo sanguíneo", next(book["Salud"].values))

    def test_conditional_details_and_cleanup(self):
        for boolean, detail in [("has_allergies", "allergies_detail"), ("has_infections", "infections_detail"),
                                ("has_operations", "operations_detail"), ("has_treatment", "treatment_detail"),
                                ("social_club", "social_club_name"), ("sports_club", "sports_club_name"),
                                ("political_group", "political_group_name"), ("community_role", "community_role_name")]:
            with self.subTest(boolean=boolean):
                form = self.supplemental({f"supp-{boolean}": "true"})
                self.assertFalse(form.is_valid())
                self.assertIn(detail, form.errors)
                form = self.supplemental({f"supp-{boolean}": "false", f"supp-{detail}": "Anterior"})
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data[detail], "")
        form = self.supplemental({"supp-has_conditions": "true", "supp-health_conditions": ["Otras"]})
        self.assertFalse(form.is_valid())
        self.assertIn("conditions_detail", form.errors)
        form = self.supplemental({"supp-has_conditions": "false", "supp-health_conditions": ["Otras"], "supp-conditions_detail": "Anterior"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["health_conditions"], [])
        self.assertEqual(form.cleaned_data["conditions_detail"], "")
        self.assertEqual(form.cleaned_data["has_conditions"], False)

    def test_multiple_choices_other_and_exclusive(self):
        for name, other, detail in [("housing_type", "Otra", "housing_type_detail"),
                                   ("housing_zone", "Otra", "housing_zone_detail"),
                                   ("housing_materials", ["Otro"], "housing_materials_detail"),
                                   ("community_problems", ["Otros"], "community_problems_detail"),
                                   ("income_contributors", ["Otras personas"], "income_contributors_detail")]:
            with self.subTest(name=name):
                form = self.supplemental({f"supp-{name}": other})
                self.assertFalse(form.is_valid())
                self.assertIn(detail, form.errors)
        for name, values in [("housing_services", ["Ninguno", "Luz"]),
                             ("community_problems", ["No lo sé", "Robos"]),
                             ("community_problems", ["Ninguno", "Prefiero no responder"]),
                             ("housing_materials", ["No existe"])]:
            form = self.supplemental({f"supp-{name}": values})
            self.assertFalse(form.is_valid())
            self.assertIn(name, form.errors)

    def test_percentage_decimals_and_measurements(self):
        for fixed, variable, valid in [("0", "100", True), ("100", "0", True),
                                       ("66.67", "33.33", True), ("20", "30", False),
                                       ("100.01", "-0.01", False), ("50.001", "49.999", False)]:
            form = self.supplemental({"supp-fixed_expenses": fixed, "supp-variable_expenses": variable})
            self.assertEqual(form.is_valid(), valid, form.errors)
        for name, value in [("height_cm", "0"), ("weight_kg", "-1"), ("weight_kg", "70.123")]:
            form = self.supplemental({f"supp-{name}": value})
            self.assertFalse(form.is_valid())
            self.assertIn(name, form.errors)
        form = self.supplemental({"supp-leisure_activities": "   "})
        self.assertFalse(form.is_valid())
        self.assertIn("leisure_activities", form.errors)

    def family_payload(self):
        return {
            "supp-register_family": "true", "family-TOTAL_FORMS": "1", "family-INITIAL_FORMS": "0",
            "family-0-relationship": "Madre", "family-0-full_name": "MARIA ROJAS",
            "family-0-occupation": "Jubilada", "family-0-birth_date": "1960-05-15",
            "family-0-lives_with_employee": "true", "family-0-financially_dependent": "false",
        }

    def test_family_registration_edit_removal_and_audit(self):
        data = self.payload()
        data.update(self.family_payload())
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 302, response.context and response.context["family_members"].errors)
        person = Employee.objects.get()
        member = person.family_members.get()
        self.assertIsNotNone(member.age)
        self.assertEqual(person.form_version, 2)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("rrhh_detail", args=[person.pk])), "MARIA ROJAS")
        edit = self.client.get(reverse("rrhh_edit", args=[person.pk]))
        self.assertContains(edit, 'value="true" selected')
        data.update({"family-INITIAL_FORMS": "1", "family-0-id": str(member.id),
                     "family-0-full_name": "MARIA ROJAS EDITADA"})
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.assertIn("family_members", ReviewEvent.objects.filter(action="edición").latest("id").changes)
        data.update({"supp-register_family": "false", "family-0-DELETE": "on"})
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(person.family_members.exists())

    def test_family_required_future_date_and_other(self):
        data = self.payload()
        data["supp-register_family"] = "true"
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Agregue al menos un familiar")
        self.assertFalse(Employee.objects.exists())
        data.update(self.family_payload())
        data["family-0-birth_date"] = "2999-01-01"
        data["family-0-relationship"] = "Otro"
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "La fecha no puede ser futura")
        self.assertContains(response, "Indique el parentesco")
        self.assertFalse(Employee.objects.exists())
        data["family-0-birth_date"] = ""
        data["family-0-relationship_detail"] = "Hermano"
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(FamilyMember.objects.get().age)

    def test_legacy_sections_can_be_completed_independently(self):
        person = self.create_registration()
        for name, _, kind in FIELDS:
            setattr(person, name, None if kind in ("bool", "measure", "percent") else ([] if kind == "multi" else ""))
        person.form_version = 1
        person.status = Employee.Status.APPROVED
        person.cuspp = "CUSPP12345"
        person.pension_commission = "Flujo"
        person.save()
        data = {key: value for key, value in self.payload().items() if not key.startswith("supp-")}
        data.update({"emp-phone": "977665544", "emp-cuspp": person.cuspp, "emp-pension_commission": "Flujo"})
        self.client.force_login(self.staff)
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.APPROVED)
        self.assertIsNone(person.has_conditions)
        self.assertIsNone(person.register_family)
        self.assertEqual(person.phone, "977665544")
        data["supp-leisure_activities"] = "Ninguna"
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.leisure_activities, "Ninguna")
        data["supp-fixed_expenses"] = "70"
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("variable_expenses", response.context["supplemental_form"].errors)
        person.refresh_from_db()
        self.assertIsNone(person.fixed_expenses)

    def test_supplemental_export_identifiers_lists_and_formula_protection(self):
        data = self.payload()
        data.update(self.family_payload())
        data["family-0-full_name"] = "Familia"
        data["supp-leisure_activities"] = "=Actividad"
        self.assertEqual(self.post_registration(data).status_code, 302)
        person = Employee.objects.get()
        self.client.force_login(self.staff)
        book = load_workbook(io.BytesIO(self.client.post(reverse("export_xlsx"), {"ids": person.pk}).content), read_only=True)
        for name in ["Familiares", "Salud", "Vivienda y comunidad", "Economía", "Relaciones sociales"]:
            self.assertEqual(book[name]["A2"].value, str(person.id))
            self.assertEqual(book[name]["C2"].value, person.document_number)
            self.assertEqual(book[name]["C2"].data_type, "s")
        family = list(book["Familiares"].values)
        self.assertEqual(dict(zip(family[0], family[1]))["Nombre familiar"], "Familia")
        social = list(book["Relaciones sociales"].values)
        self.assertEqual(social[1][-1], "'=Actividad")
        housing = list(book["Vivienda y comunidad"].values)
        self.assertEqual(dict(zip(housing[0], housing[1]))["Servicios disponibles"], "Agua, Luz")


    def test_invalid_supplemental_data_is_atomic_and_keeps_entered_values(self):
        data = self.payload()
        data.update(self.family_payload())
        data["supp-fixed_expenses"] = "60"
        data["supp-variable_expenses"] = "25"
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "deben sumar 100")
        self.assertContains(response, 'value="MARIA ROJAS"')
        self.assertContains(response, 'value="60"')
        self.assertFalse(Employee.objects.exists())
        self.assertFalse(FamilyMember.objects.exists())

    def test_legacy_unknown_answers_export_as_unknown_not_no(self):
        person = self.create_registration()
        person.form_version = 1
        person.has_conditions = None
        person.register_family = None
        person.save()
        self.client.force_login(self.staff)
        book = load_workbook(io.BytesIO(self.client.post(reverse("export_xlsx"), {"ids": person.pk}).content), read_only=True)
        self.assertIsNone(book["Salud"]["E2"].value)
        self.assertEqual(list(book["Colaboradores"].values)[1][-1], "Sin completar")

    def test_family_boolean_answers_are_not_preselected(self):
        family = FamilyMemberFormSet(instance=Employee(form_version=2), prefix="family")
        self.assertIsNone(family.empty_form["lives_with_employee"].value())
        self.assertIsNone(family.empty_form["financially_dependent"].value())


    def test_family_ownership_and_omitted_rows_are_validated(self):
        person = self.create_registration()
        member = FamilyMember.objects.create(employee=person, relationship="Madre", full_name="FAMILIAR",
                                              lives_with_employee=True, financially_dependent=False)
        data = self.payload()
        family = FamilyMemberFormSet(data, instance=person, prefix="family")
        family.register_family = False
        self.assertFalse(family.is_valid())
        other = Employee.objects.create(document_type="DNI", document_number="00000001", birth_date=person.birth_date,
                                         essalud_vida=False, disability=False)
        data.update(self.family_payload())
        data.update({"family-INITIAL_FORMS": "1", "family-0-id": str(member.id)})
        family = FamilyMemberFormSet(data, instance=other, prefix="family")
        family.register_family = True
        self.assertFalse(family.is_valid())
        self.assertIn("Seleccione un familiar de este colaborador", str(family.non_form_errors()))
        member.refresh_from_db()
        self.assertEqual(member.employee_id, person.pk)


class StatusLockTests(TransactionTestCase):
    def test_employee_remains_locked_until_audit_is_saved(self):
        person = Employee.objects.create(
            document_type="DNI", document_number="12345678",
            birth_date=date(1995, 2, 10), disability=False,
        )
        staff = get_user_model().objects.create_user(username="lock_test", is_staff=True)
        self.client.force_login(staff)
        create_event = ReviewEvent.objects.create

        def competing_transaction():
            try:
                with transaction.atomic():
                    Employee.objects.select_for_update(nowait=True).get(pk=person.pk)
            except OperationalError as error:
                return getattr(error.__cause__, "sqlstate", None)
            finally:
                connections.close_all()
            return None

        def audit_while_locked(**kwargs):
            with ThreadPoolExecutor(max_workers=1) as pool:
                # PostgreSQL lock_not_available: a different connection cannot
                # modify this employee while the audit event is being saved.
                self.assertEqual(pool.submit(competing_transaction).result(timeout=5), "55P03")
            return create_event(**kwargs)

        with patch("onboarding.views.ReviewEvent.objects.create", side_effect=audit_while_locked):
            response = self.client.post(reverse("rrhh_status", args=[person.pk]), {
                "status": "observado", "note": "Comprobar bloqueo",
            })
        self.assertEqual(response.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.OBSERVED)
        self.assertEqual(person.events.get().changes["estado"], {
            "antes": Employee.Status.PENDING, "después": Employee.Status.OBSERVED,
        })
        # The lock is released when the request transaction commits.
        with ThreadPoolExecutor(max_workers=1) as pool:
            self.assertIsNone(pool.submit(competing_transaction).result(timeout=5))


class SupplementalMigrationTests(TransactionTestCase):
    def test_migration_preserves_existing_state_without_fabricating_answers(self):
        from datetime import date
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor

        previous = [("onboarding", "0001_initial")]
        current = [("onboarding", "0002_employee_allergies_detail_employee_blood_group_and_more")]
        latest = MigrationExecutor(connection).loader.graph.leaf_nodes("onboarding")
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(previous)
            old_employee = executor.loader.project_state(previous).apps.get_model("onboarding", "Employee")
            person = old_employee.objects.create(document_type="DNI", document_number="00000001", given_names="PREVIO",
                                                  birth_date=date(1990, 1, 1), essalud_vida=False, disability=False, status="aprobado")
            executor = MigrationExecutor(connection)
            executor.migrate(current)
            employee = executor.loader.project_state(current).apps.get_model("onboarding", "Employee").objects.get(pk=person.pk)
            self.assertEqual(employee.form_version, 1)
            self.assertEqual(employee.status, "aprobado")
            self.assertEqual(employee.given_names, "PREVIO")
            self.assertIsNone(employee.register_family)
            self.assertIsNone(employee.has_conditions)
            self.assertIsNone(employee.fixed_expenses)
            self.assertEqual(employee.housing_services, [])
        finally:
            MigrationExecutor(connection).migrate(latest)
