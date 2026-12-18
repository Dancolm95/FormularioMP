import io

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import ApplicantAttachment, CatalogOption, Employee, FamilyMember, PaymentAccount, ReviewEvent
from . import tests as fixtures
from .test_attachment_helpers import RegistrationUploadsMixin


class TemporaryRegistrationTests(RegistrationUploadsMixin, TestCase):
    setUpTestData = classmethod(fixtures.RegistrationFlowTests.setUpTestData.__func__)
    uniform_fields = {"shirt_size", "jacket_size", "glove_size", "pants_size", "shoe_size"}
    personal_fields = {
        "document_type", "document_number", "paternal_surname", "maternal_surname",
        "given_names", "sex", "nationality", "birth_date", "marital_status", "phone", "email",
        "emergency_name", "emergency_relationship", "emergency_phone",
        "department", "province", "district", "address", "address_reference",
    } | uniform_fields

    def payload(self, **overrides):
        data = {
            key: value for key, value in fixtures.RegistrationFlowTests.payload(self).items()
            if key.startswith("salary-") or key.removeprefix("emp-") in self.personal_fields
        }
        data.update(overrides)
        return data

    def create_temporary(self, **overrides):
        data = self.payload(**overrides)
        response = self.post_registration(data, "register_temporary")
        self.assertRedirects(response, reverse("thanks"))
        return Employee.objects.get(document_number=data["emp-document_number"])

    def test_five_data_sections_and_29_employee_and_payment_fields(self):
        person = self.create_temporary()
        self.client.force_login(self.staff)
        for url in (reverse("register_temporary"), reverse("rrhh_edit", args=[person.pk])):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Temporal")
            self.assertEqual(set(response.context["employee_form"].fields), self.personal_fields)
            self.assertEqual(len(response.context["salary_form"].fields), 5)
            self.assertEqual([title for title, _ in response.context["employee_groups"]], [
                "Datos personales", "Datos de pago", "Tallas de uniforme", "Contacto de emergencia", "Dirección",
            ])
            self.assertContains(response, "<h2>Tallas de uniforme</h2>", html=True)
            for name in self.uniform_fields:
                self.assertTrue(response.context["employee_form"].fields[name].required)
            self.assertIsNone(response.context["supplemental_form"])
            self.assertIsNone(response.context["family_members"])
            for heading in ("Estudios", "Pensión", "Datos de salud", "Datos familiares", "Economía", "Cuenta CTS"):
                self.assertNotContains(response, f"<h2>{heading}</h2>", html=True)
            self.assertFalse(response.context["employee_form"].fields["maternal_surname"].required)
            self.assertFalse(response.context["employee_form"].fields["address_reference"].required)

    def test_extra_fields_and_registration_type_are_ignored(self):
        person = self.create_temporary(**{
            "registration_type": "planilla", "emp-registration_type": "planilla", "emp-form_version": "1",
            "emp-pension_regime": "AFP Integra", "emp-cuspp": "INJECTED",
            "emp-disability": "true", "emp-education_level": "Inventada",
            "supp-has_conditions": "true", "supp-health_conditions": ["Diabetes"],
            "family-TOTAL_FORMS": "1", "family-0-full_name": "INJECTED",
            "cts-bank": "Banco de prueba", "cts-account_number": "123456",
        })
        self.assertEqual(person.registration_type, "temporal")
        self.assertEqual(person.form_version, 2)
        self.assertIsNone(person.disability)
        self.assertIsNone(person.has_conditions)
        self.assertIsNone(person.register_family)
        self.assertEqual(person.health_conditions, [])
        for field in ("pension_regime", "cuspp", "education_level"):
            self.assertEqual(getattr(person, field), "")
        for field in self.uniform_fields:
            self.assertEqual(getattr(person, field), self.payload()[f"emp-{field}"])
        self.assertFalse(FamilyMember.objects.exists())
        self.assertEqual(person.accounts.get().kind, PaymentAccount.Kind.SALARY)
        self.assertEqual(person.events.get().action, "envío público")

    def test_temporal_can_be_approved_and_edited_with_audit(self):
        person = self.create_temporary()
        self.client.force_login(self.staff)
        self.client.post(reverse("rrhh_status", args=[person.pk]), {"status": "aprobado"})
        person.refresh_from_db()
        self.assertEqual(person.status, Employee.Status.APPROVED)
        self.assertIsNotNone(person.approved_at)
        data = self.payload(**{
            "emp-address": "AV NUEVA 456", "registration_type": "planilla",
            "emp-registration_type": "planilla", "emp-disability": "false",
            "emp-pension_regime": "AFP Integra", "supp-leisure_activities": "INJECTED",
        })
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.registration_type, "temporal")
        self.assertEqual(person.status, Employee.Status.APPROVED)
        self.assertIsNone(person.disability)
        self.assertEqual(person.pension_regime, "")
        self.assertEqual(person.leisure_activities, "")
        self.assertEqual(person.address, "AV NUEVA 456")
        changes = person.events.get(action="edición").changes
        self.assertEqual(set(changes), {"address"})
        self.assertEqual(changes["address"]["después"], person.address)
        detail = self.client.get(reverse("rrhh_detail", args=[person.pk]))
        self.assertContains(detail, "Temporal")
        self.assertContains(detail, person.address)
        self.assertContains(detail, person.emergency_name)
        self.assertContains(detail, "<h2>Tallas de uniforme</h2>", html=True)
        self.assertNotContains(detail, "CUSPP")

    def test_uniform_sizes_are_required_and_validated_in_public_registration(self):
        for value in ("", "Inventada"):
            with self.subTest(value=value):
                data = self.payload(**{f"emp-{name}": value for name in self.uniform_fields})
                response = self.post_registration(data, "register_temporary")
                self.assertEqual(set(response.context["employee_form"].errors), self.uniform_fields)
                self.assertFalse(Employee.objects.exists())
                self.assertFalse(PaymentAccount.objects.exists())
                self.object_store.put_object.assert_not_called()

        for category in ("uniform_alpha", "uniform_pants", "uniform_shoes"):
            CatalogOption.objects.create(category=category, label="NO APLICA")
        person = self.create_temporary(**{f"emp-{name}": "NO APLICA" for name in self.uniform_fields})
        for name in self.uniform_fields:
            self.assertEqual(getattr(person, name), "NO APLICA")

    def test_existing_temporal_can_leave_uniform_pending_or_complete_it(self):
        person = self.create_temporary()
        Employee.objects.filter(pk=person.pk).update(**{name: "" for name in self.uniform_fields})
        self.client.force_login(self.staff)
        url = reverse("rrhh_edit", args=[person.pk])
        response = self.client.get(url)
        for name in self.uniform_fields:
            self.assertFalse(response.context["employee_form"].fields[name].required)
        detail = self.client.get(reverse("rrhh_detail", args=[person.pk]))
        sections = dict(detail.context["temporary_sections"])
        self.assertEqual([value for _, value in sections["Tallas de uniforme"]], [""] * 5)

        blank_uniform = {f"emp-{name}": "" for name in self.uniform_fields}
        data = self.payload(**blank_uniform, **{"emp-address": "AV NUEVA 456"})
        self.assertRedirects(self.client.post(url, data), reverse("rrhh_detail", args=[person.pk]))
        person.refresh_from_db()
        self.assertEqual(person.address, "AV NUEVA 456")
        for name in self.uniform_fields:
            self.assertEqual(getattr(person, name), "")

        data["emp-shirt_size"] = "M"
        response = self.client.post(url, data)
        self.assertEqual(set(response.context["employee_form"].errors), self.uniform_fields - {"shirt_size"})
        person.refresh_from_db()
        self.assertEqual(person.shirt_size, "")

        data = self.payload(**{"emp-address": person.address})
        self.assertRedirects(self.client.post(url, data), reverse("rrhh_detail", args=[person.pk]))
        person.refresh_from_db()
        changes = person.events.filter(action="edición").latest("created_at").changes
        self.assertEqual(set(changes), self.uniform_fields)
        for name in self.uniform_fields:
            self.assertEqual(getattr(person, name), data[f"emp-{name}"])
            self.assertEqual(changes[name]["después"], getattr(person, name))

        response = self.client.post(url, {**data, **blank_uniform})
        self.assertEqual(set(response.context["employee_form"].errors), self.uniform_fields)
        person.refresh_from_db()
        self.assertEqual(person.shirt_size, "M")

    def test_incomplete_or_invalid_temporal_is_atomic(self):
        for field, value in (("emp-phone", "bad"), ("salary-cci", "0" * 19), ("emp-birth_date", "2020-01-01")):
            response = self.post_registration(self.payload(**{field: value}), "register_temporary")
            self.assertContains(response, "No se envió el registro.")
            self.assertContains(response, 'value="ANA MARIA"')
            for model in (Employee, PaymentAccount, ReviewEvent):
                self.assertFalse(model.objects.exists())
        person = self.create_temporary()
        self.client.force_login(self.staff)
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), self.payload(**{
            "emp-address": "NO GUARDAR", "salary-cci": "bad",
        }))
        self.assertContains(response, "No se guardaron los cambios.")
        person.refresh_from_db()
        self.assertEqual(person.address, "AV PRUEBA 123")
        self.assertFalse(person.events.filter(action="edición").exists())

    def test_planilla_cannot_skip_its_sections_by_spoofing_type(self):
        response = self.post_registration(self.payload(**{"emp-registration_type": "temporal"}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["employee_form"].instance.registration_type, "planilla")
        self.assertIn("disability", response.context["employee_form"].errors)
        self.assertIn("pension_regime", response.context["employee_form"].errors)
        self.assertFalse(Employee.objects.exists())

    def test_duplicates_are_shared_by_planilla_and_temporal(self):
        for existing_route, target_route in (("register", "register_temporary"), ("register_temporary", "register")):
            ApplicantAttachment.objects.all().delete()
            Employee.objects.all().delete()
            data = fixtures.RegistrationFlowTests.payload(self)
            self.assertEqual(self.post_registration(data, existing_route).status_code, 302)
            for duplicated in ("emp-document_number", "emp-phone", "emp-email"):
                attempt = fixtures.RegistrationFlowTests.payload(self)
                attempt.update({"emp-document_number": "23456789", "emp-phone": "977665544", "emp-email": "other@example.test"})
                attempt[duplicated] = data[duplicated].upper() if duplicated == "emp-email" else data[duplicated]
                self.assertEqual(self.client.post(reverse(target_route), attempt).status_code, 400)
                self.assertEqual(Employee.objects.count(), 1)

    def test_exports_separate_types_and_preserve_all_states_and_text(self):
        self.assertEqual(self.post_registration(fixtures.RegistrationFlowTests.payload(self)).status_code, 302)
        planilla = Employee.objects.get()
        for index, status in enumerate(Employee.Status.values, start=1):
            person = self.create_temporary(**{
                "emp-document_number": f"{index:08d}", "emp-phone": f"90000000{index}",
                "emp-email": f"temp{index}@example.test", "emp-address": "=FORMULA",
            })
            person.status = status
            person.save()
        self.client.force_login(self.staff)
        listing = self.client.get(reverse("rrhh_list"))
        self.assertContains(listing, "Planilla")
        self.assertContains(listing, "Temporal")
        self.assertContains(listing, "Descargar Registro Planilla")
        self.assertContains(listing, "Descargar Registro Temporal")
        book = load_workbook(io.BytesIO(self.client.post(reverse("export_xlsx"), {"ids": planilla.pk}).content), read_only=True)
        self.assertEqual(book.sheetnames, ["Colaboradores", "Cuentas", "Familiares", "Salud", "Vivienda y comunidad", "Economía", "Relaciones sociales"])
        self.assertEqual(list(book["Colaboradores"].values)[1][0], str(planilla.pk))
        self.assertEqual(len(list(book["Colaboradores"].values)), 2)
        temps = list(Employee.objects.exclude(pk=planilla.pk).values_list("pk", flat=True))
        response = self.client.post(reverse("export_temporary_xlsx"), {"ids": temps})
        self.assertIn('filename="altas_temporales.xlsx"', response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "no-store")
        book = load_workbook(io.BytesIO(response.content), read_only=True)
        self.assertEqual(book.sheetnames, ["Colaboradores", "Cuentas"])
        rows = list(book["Colaboradores"].values)
        headers, people = rows[0], rows[1:]
        self.assertEqual(len(people), 3)
        self.assertEqual({row[headers.index("Estado")] for row in people}, set(Employee.Status.values))
        self.assertNotIn(str(planilla.pk), {row[0] for row in people})
        for label in ("Discapacidad", "Plan salud", "Régimen pensionario", "Situación educativa", "Registrará familiares"):
            self.assertNotIn(label, headers)
        uniform = {"Talla polo": "M", "Talla casaca/chaleco": "M", "Talla guantes": "M",
                   "Talla pantalón": "32", "Talla botas": "40"}
        for label, value in uniform.items():
            self.assertTrue(all(row[headers.index(label)] == value for row in people))
        self.assertEqual(people[0][headers.index("Dirección")], "'=FORMULA")
        self.assertEqual(people[0][headers.index("Número documento")], "00000001")
        accounts = list(book["Cuentas"].values)[1:]
        self.assertEqual({row[1] for row in accounts}, {row[0] for row in people})
        self.assertEqual(accounts[0][6], "001234567890")
        self.assertEqual(accounts[0][7], "12345678901234567890")

    def test_empty_temporal_export_and_access_control(self):
        response = self.client.get(reverse("export_temporary_xlsx"))
        self.assertEqual(response.status_code, 302)
        user = get_user_model().objects.create_user(username="not_hr")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("export_temporary_xlsx")).status_code, 302)
        self.client.force_login(self.staff)
        url = reverse("export_temporary_xlsx")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url), reverse("rrhh_list"))
