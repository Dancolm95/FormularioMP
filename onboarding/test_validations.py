from datetime import date
from unittest.mock import patch

from django import forms
from django.test import TestCase
from django.urls import reverse

from .forms import EmployeeForm, PaymentForm
from .models import Employee, FamilyMember, PaymentAccount, ReviewEvent
from .supplemental_forms import FamilyMemberForm, SupplementalForm
from . import tests as fixtures
from .validators import validate_phone, birth_date_limits
from .supplemental import FIELDS, DEPENDENCIES
from .test_attachment_helpers import RegistrationUploadsMixin


class FieldValidationTests(RegistrationUploadsMixin, TestCase):
    setUpTestData = classmethod(fixtures.RegistrationFlowTests.setUpTestData.__func__)
    payload = fixtures.RegistrationFlowTests.payload
    family_payload = fixtures.RegistrationFlowTests.family_payload
    create_registration = fixtures.RegistrationFlowTests.create_registration

    def employee(self, **overrides):
        data = self.payload()
        data.update({f"emp-{key}": value for key, value in overrides.items()})
        return EmployeeForm(data, instance=Employee(form_version=2), prefix="emp", public=True)

    def test_every_field_required_lengths_and_choices(self):
        """Exercise every exposed field, including optional empty values and tampered choices."""
        payload = self.payload()
        payload.update(self.family_payload())
        factories = (
            lambda data: EmployeeForm(data, instance=Employee(form_version=2), prefix="emp"),
            lambda data: PaymentForm(data, prefix="salary"),
            lambda data: FamilyMemberForm(data, prefix="family-0"),
            lambda data: SupplementalForm(data, instance=Employee(form_version=2), prefix="supp"),
        )
        for factory in factories:
            baseline = factory(payload)
            self.assertTrue(baseline.is_valid(), baseline.errors)
            for name, field in baseline.fields.items():
                key = baseline.add_prefix(name)
                with self.subTest(form=baseline.prefix, field=name, case="empty"):
                    data = {**payload, key: ""}
                    form = factory(data)
                    form.is_valid()
                    self.assertEqual(name in form.errors, field.required)
                if isinstance(field, forms.CharField) and field.max_length:
                    with self.subTest(form=baseline.prefix, field=name, case="length"):
                        form = factory({**payload, key: "A" * (field.max_length + 1)})
                        form.is_valid()
                        # Inactive conditional values are deliberately discarded.
                        if not field.widget.attrs.get("data-depends-on"):
                            self.assertIn(name, form.errors)
                if isinstance(field, forms.ChoiceField) or isinstance(field.widget, forms.Select):
                    with self.subTest(form=baseline.prefix, field=name, case="choice"):
                        value = ["Inventado"] if isinstance(field, forms.MultipleChoiceField) else "Inventado"
                        form = factory({**payload, key: value})
                        form.is_valid()
                        if not field.widget.attrs.get("data-depends-on"):
                            self.assertIn(name, form.errors)

    def test_names_accept_unicode_and_reject_unrequested_characters(self):
        for value in ("María José", "O’Connor", "D'Ávila", "Jean-Luc", "李 明", "Jose\u0301"):
            form = self.employee(given_names=value)
            self.assertTrue(form.is_valid(), form.errors)
        for name in ("given_names", "paternal_surname", "maternal_surname", "emergency_name"):
            for value in ("Ana123", "<script>", "---", "=Nombre", "Ana🙂"):
                form = self.employee(**{name: value})
                self.assertFalse(form.is_valid())
                self.assertIn(name, form.errors)

    def test_document_formats_and_invalid_email(self):
        from .models import CatalogOption
        CatalogOption.objects.create(category="document_type", label="Pasaporte")
        CatalogOption.objects.create(category="document_type", label="Carnet de Extranjería")
        for kind, number, valid in (("DNI", "00123456", True), ("DNI", "00 123 456", True),
                                    ("DNI", "1234567", False), ("DNI", "123456789", False),
                                    ("DNI", "1234abcd", False), ("DNI", "１２３４５６７８", False),
                                    ("Carnet de Extranjería", "1234567", False),
                                    ("Carnet de Extranjería", "01234567", True),
                                    ("Carnet de Extranjería", "012345678", True),
                                    ("Carnet de Extranjería", "0123456789", False),
                                    ("Carnet de Extranjería", "1234567A", False),
                                    ("Pasaporte", "ab-0123", True), ("Pasaporte", "AB/1234", False)):
            form = self.employee(document_type=kind, document_number=number)
            self.assertEqual(form.is_valid(), valid, form.errors)
            if valid:
                self.assertEqual(form.cleaned_data["document_number"], number.replace(" ", "").upper())
            if kind == "Carnet de Extranjería":
                temporary = EmployeeForm(
                    {**self.payload(), "emp-document_type": kind, "emp-document_number": number},
                    instance=Employee(form_version=2, registration_type="temporal"),
                    prefix="emp", public=True,
                )
                self.assertEqual(temporary.is_valid(), valid, temporary.errors)
        for email in ("sin-correo", "ana@", "ana ejemplo@example.test"):
            form = self.employee(email=email)
            self.assertFalse(form.is_valid())
            self.assertIn("email", form.errors)

    def test_all_active_supplemental_texts_lengths_controls_and_cleanup(self):
        for name, _, kind in FIELDS:
            if kind not in ("text", "name"):
                continue
            data = self.payload()

            def enable(field):
                if field not in DEPENDENCIES:
                    return
                parent, expected = DEPENDENCIES[field]
                enable(parent)
                parent_kind = next((k for n, _, k in FIELDS if n == parent), None)
                data[f"emp-{parent}" if parent == "disability" else f"supp-{parent}"] = [expected] if parent_kind == "multi" else expected

            enable(name)
            if name == "community_position":
                data["supp-community_role_name"] = "Organización comunitaria"
            limit = 1000 if kind == "text" else 180
            for value, valid in (("A" * limit, True), ("A" * (limit + 1), False), ("Texto\x1boculto", False)):
                with self.subTest(field=name, length=len(value), valid=valid):
                    form = SupplementalForm({**data, f"supp-{name}": value}, instance=Employee(form_version=2), prefix="supp")
                    self.assertEqual(form.is_valid(), valid, form.errors)
                    if not valid:
                        self.assertIn(name, form.errors)
            if name in DEPENDENCIES:
                parent, _ = DEPENDENCIES[name]
                # For boolean-controlled details, obsolete invalid text must not block submission.
                if next((k for n, _, k in FIELDS if n == parent), None) == "bool":
                    form = SupplementalForm({**data, f"supp-{parent}": "false", f"supp-{name}": "A" * (limit + 1)}, instance=Employee(form_version=2), prefix="supp")
                    self.assertTrue(form.is_valid(), form.errors)
                    self.assertEqual(form.cleaned_data[name], "")

    def test_family_inactive_detail_discarded_even_when_invalid(self):
        data = {**self.family_payload(), "family-0-relationship_detail": "A" * 1001}
        form = FamilyMemberForm(data, prefix="family-0")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["relationship_detail"], "")

    def test_phones_format_and_normalization(self):
        for value in ("999888777", "999 888 777", "+51 999-888-777", "+51999888777"):
            self.assertEqual(validate_phone(value), "999888777")
        for value in ("abc999888777", "899888777", "99988877", "9998887777", "+1 999888777", "51999888777", "９９９８８８７７７"):
            for field in ("phone", "emergency_phone"):
                form = self.employee(**{field: value})
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_age_exact_birthdays_and_leap_days(self):
        with patch("django.utils.timezone.localdate", return_value=date(2026, 11, 27)):
            self.assertEqual(birth_date_limits(), (date(1965, 11, 28), date(2008, 11, 27)))
            for birth, valid in (("2008-11-27", True), ("2008-11-28", False), ("1965-11-28", True), ("1965-11-27", False), ("2027-01-01", False)):
                self.assertEqual(self.employee(birth_date=birth).is_valid(), valid)
        with patch("django.utils.timezone.localdate", return_value=date(2026, 2, 28)):
            self.assertFalse(self.employee(birth_date="2008-02-29").is_valid())
        with patch("django.utils.timezone.localdate", return_value=date(2026, 3, 1)):
            self.assertTrue(self.employee(birth_date="2008-02-29").is_valid())

    def test_measure_limits_and_precision(self):
        for name, minimum, maximum in (("height_cm", 120, 230), ("weight_kg", 40, 120)):
            for value, valid in (("", True), (str(minimum), True), (str(maximum), True), (str(minimum - .01), False), (str(maximum + .01), False), (f"{minimum}.001", False)):
                data = {**self.payload(), f"supp-{name}": value}
                form = SupplementalForm(data, instance=Employee(form_version=2), prefix="supp")
                self.assertEqual(form.is_valid(), valid, (name, value, form.errors))

    def test_graduation_year_format_and_coherence(self):
        # Primary studies do not require career/institution.
        from .models import CatalogOption
        CatalogOption.objects.create(category="education_level", label="Primaria Completa")
        for year, valid in (("", True), ("1995", True), ("2026", True), ("1994", False), ("2027", False), ("95", False), ("02020", False), ("+2020", False), ("2020.0", False)):
            with patch("django.utils.timezone.localdate", return_value=date(2026, 11, 27)):
                form = self.employee(education_level="Primaria Completa", graduation_year=year)
                self.assertEqual(form.is_valid(), valid, (year, form.errors))

    def test_account_cci_ascii_digits_and_leading_zeros(self):
        for field, values in (("cci", (("0" * 20, True), ("1" * 19, False), ("1" * 21, False), ("１" * 20, False))),
                              ("account_number", (("000001", True), ("1" * 40, True), ("1" * 5, False), ("1" * 41, False), ("123abc", False)))):
            for value, valid in values:
                form = PaymentForm({**self.payload(), f"salary-{field}": value}, prefix="salary")
                self.assertEqual(form.is_valid(), valid, form.errors)
                if valid:
                    self.assertEqual(form.cleaned_data[field], value)
        self.assertTrue(PaymentForm({}, optional=True).is_valid())
        self.assertFalse(PaymentForm({"bank": "Banco de prueba"}, optional=True).is_valid())

    def test_controls_and_flexible_descriptions(self):
        for text, valid in (("Calle 123 #4, dpto. B", True), ("Lectura\ny música\tpopular", True), ("Texto\x1boculto", False), ("Texto\u202eoculto", False)):
            form = self.employee(address=text)
            self.assertEqual(form.is_valid(), valid, form.errors)
            supplemental = SupplementalForm({**self.payload(), "supp-leisure_activities": text}, instance=Employee(form_version=2), prefix="supp")
            self.assertEqual(supplemental.is_valid(), valid, supplemental.errors)

    def test_public_internal_fields_ignored_and_phone_duplicate_normalized(self):
        data = self.payload()
        data.update({"emp-phone": "+51 999-888-777", "emp-status": "aprobado", "emp-review_note": "Inyectado", "emp-cuspp": "Inyectado", "emp-pension_commission": "Flujo", "cts-bank": "Banco de prueba"})
        self.assertEqual(self.post_registration(data).status_code, 302)
        person = Employee.objects.get()
        self.assertEqual(person.phone, "999888777")
        self.assertEqual(person.status, "pendiente")
        self.assertEqual(person.review_note, "")
        self.assertEqual(person.cuspp, "")
        self.assertEqual(person.pension_commission, "")
        self.assertEqual(person.accounts.count(), 1)
        data.update({"emp-document_number": "23456789", "emp-email": "otra@example.test", "emp-phone": "+51999888777"})
        self.assertEqual(self.post_registration(data).status_code, 400)
        self.assertEqual(Employee.objects.count(), 1)

    def test_invalid_post_is_atomic_and_preserves_values_in_public_and_hr(self):
        data = self.payload()
        data.update(self.family_payload())
        data.update({"emp-phone": "abc999888777", "family-0-full_name": "Ana123", "salary-cci": "0" * 19})
        response = self.post_registration(data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="Ana123"')
        for model in (Employee, PaymentAccount, FamilyMember, ReviewEvent):
            self.assertFalse(model.objects.exists())
        person = self.create_registration()
        before = ReviewEvent.objects.count()
        self.client.force_login(self.staff)
        response = self.client.post(reverse("rrhh_edit", args=[person.pk]), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="abc999888777"')
        person.refresh_from_db()
        self.assertEqual(person.phone, "999888777")
        self.assertEqual(ReviewEvent.objects.count(), before)

    def test_inactive_catalogs_and_mismatched_locations(self):
        from .models import CatalogOption, Location
        CatalogOption.objects.filter(category="sex", label="Femenino").update(active=False)
        form = self.employee()
        self.assertFalse(form.is_valid())
        self.assertIn("sex", form.errors)
        Location.objects.create(department="OTRO", province="OTRA", district="OTRO")
        form = self.employee(province="OTRA", district="OTRO")
        self.assertFalse(form.is_valid())
        self.assertIn("district", form.errors)
