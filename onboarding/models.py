import uuid
import re

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class CatalogOption(models.Model):
    category = models.CharField(max_length=40)
    label = models.CharField(max_length=180)
    active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["category", "order", "label"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "label"], name="unique_catalog_label"
            )
        ]

    def __str__(self):
        return self.label


class Location(models.Model):
    department = models.CharField(max_length=80)
    province = models.CharField(max_length=80)
    district = models.CharField(max_length=80)

    class Meta:
        ordering = ["department", "province", "district"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "province", "district"], name="unique_location"
            )
        ]

    def __str__(self):
        return f"{self.department} - {self.province} - {self.district}"


class Employee(models.Model):
    class Status(models.TextChoices):
        PENDING = "pendiente", "Pendiente"
        OBSERVED = "observado", "Observado"
        APPROVED = "aprobado", "Aprobado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    document_type = models.CharField(max_length=60)
    document_number = models.CharField(max_length=24)
    paternal_surname = models.CharField(max_length=100)
    maternal_surname = models.CharField(max_length=100, blank=True)
    given_names = models.CharField(max_length=140)
    sex = models.CharField(max_length=30)
    nationality = models.CharField(max_length=80)
    birth_date = models.DateField()
    marital_status = models.CharField(max_length=40)
    phone = models.CharField(max_length=24)
    email = models.EmailField()
    education_level = models.CharField(max_length=100, blank=True)
    career = models.CharField(max_length=180, blank=True)
    institution = models.CharField(max_length=180, blank=True)
    training_center_type = models.CharField(max_length=60, blank=True)
    graduation_year = models.PositiveSmallIntegerField(null=True, blank=True)
    health_plan = models.CharField(max_length=70)
    pension_regime = models.CharField(max_length=90)
    pension_commission = models.CharField(max_length=30, blank=True)
    cuspp = models.CharField(max_length=30, blank=True)
    essalud_vida = models.BooleanField(null=True, blank=True)
    disability = models.BooleanField()
    department = models.CharField(max_length=80)
    province = models.CharField(max_length=80)
    district = models.CharField(max_length=80)
    address = models.CharField(max_length=240)
    address_reference = models.CharField(max_length=240, blank=True)
    shirt_size = models.CharField(max_length=20)
    jacket_size = models.CharField(max_length=20)
    glove_size = models.CharField(max_length=20)
    pants_size = models.CharField(max_length=20)
    shoe_size = models.CharField(max_length=20)
    emergency_name = models.CharField(max_length=180)
    emergency_relationship = models.CharField(max_length=80)
    emergency_phone = models.CharField(max_length=24)
    form_version = models.PositiveSmallIntegerField(default=1)
    register_family = models.BooleanField(null=True, blank=True)
    has_conditions = models.BooleanField(null=True, blank=True)
    health_conditions = models.JSONField(default=list, blank=True)
    conditions_detail = models.CharField(max_length=1000, blank=True)
    has_allergies = models.BooleanField(null=True, blank=True)
    allergies_detail = models.CharField(max_length=1000, blank=True)
    has_infections = models.BooleanField(null=True, blank=True)
    infections_detail = models.CharField(max_length=1000, blank=True)
    has_operations = models.BooleanField(null=True, blank=True)
    operations_detail = models.CharField(max_length=1000, blank=True)
    has_treatment = models.BooleanField(null=True, blank=True)
    treatment_detail = models.CharField(max_length=1000, blank=True)
    height_cm = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    weight_kg = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    blood_group = models.CharField(max_length=180, blank=True)
    disability_detail = models.CharField(max_length=1000, blank=True)
    housing_type = models.CharField(max_length=180, blank=True)
    housing_type_detail = models.CharField(max_length=1000, blank=True)
    housing_zone = models.CharField(max_length=180, blank=True)
    housing_zone_detail = models.CharField(max_length=1000, blank=True)
    housing_services = models.JSONField(default=list, blank=True)
    housing_materials = models.JSONField(default=list, blank=True)
    housing_materials_detail = models.CharField(max_length=1000, blank=True)
    community_problems = models.JSONField(default=list, blank=True)
    community_problems_detail = models.CharField(max_length=1000, blank=True)
    income_contributors = models.JSONField(default=list, blank=True)
    income_contributors_detail = models.CharField(max_length=1000, blank=True)
    business_income = models.BooleanField(null=True, blank=True)
    fixed_expenses = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    variable_expenses = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    social_club = models.BooleanField(null=True, blank=True)
    social_club_name = models.CharField(max_length=180, blank=True)
    sports_club = models.BooleanField(null=True, blank=True)
    sports_club_name = models.CharField(max_length=180, blank=True)
    political_group = models.BooleanField(null=True, blank=True)
    political_group_name = models.CharField(max_length=180, blank=True)
    community_role = models.BooleanField(null=True, blank=True)
    community_role_name = models.CharField(max_length=180, blank=True)
    community_position = models.CharField(max_length=180, blank=True)
    leisure_activities = models.CharField(max_length=1000, blank=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["document_type", "document_number"],
                name="unique_employee_document",
            ),
            models.UniqueConstraint(
                fields=["phone"],
                condition=~models.Q(phone=""),
                name="unique_employee_phone",
            ),
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="unique_employee_email_ci",
            ),
        ]

    def save(self, *args, **kwargs):
        self.phone = re.sub(r"\D", "", self.phone or "")
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        return " ".join(
            x
            for x in [self.paternal_surname, self.maternal_surname, self.given_names]
            if x
        )

    @property
    def age(self):
        from django.utils import timezone

        today = timezone.localdate()
        return (
            today.year
            - self.birth_date.year
            - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))
        )

    @property
    def birthday_month(self):
        from django.utils.dates import MONTHS

        return str(MONTHS[self.birth_date.month]).upper()

    @property
    def is_afp(self):
        return "AFP" in self.pension_regime.upper()

    def __str__(self):
        return f"{self.full_name} ({self.document_number})"


class PaymentAccount(models.Model):
    class Kind(models.TextChoices):
        SALARY = "SALARIO", "Sueldo"
        CTS = "CTS", "CTS"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="accounts"
    )
    kind = models.CharField(max_length=8, choices=Kind.choices)
    bank = models.CharField(max_length=100)
    account_type = models.CharField(max_length=60)
    account_number = models.CharField(max_length=40)
    cci = models.CharField(max_length=40)
    currency = models.CharField(max_length=20)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["kind"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "kind"], name="unique_payment_kind"
            )
        ]


class Dependent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="dependents"
    )
    document_type = models.CharField(max_length=60)
    document_number = models.CharField(max_length=24)
    paternal_surname = models.CharField(max_length=100)
    maternal_surname = models.CharField(max_length=100, blank=True)
    given_names = models.CharField(max_length=140)
    sex = models.CharField(max_length=30)
    nationality = models.CharField(max_length=80)
    birth_date = models.DateField()
    relationship = models.CharField(max_length=90)
    supporting_document = models.CharField(max_length=180)
    health_plan = models.CharField(max_length=70)
    disability = models.BooleanField()
    department = models.CharField(max_length=80)
    province = models.CharField(max_length=80)
    district = models.CharField(max_length=80)
    address = models.CharField(max_length=240)
    address_reference = models.CharField(max_length=240, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["given_names", "paternal_surname"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "document_type", "document_number"],
                name="unique_dependent_document",
            )
        ]

    @property
    def full_name(self):
        return " ".join(
            x
            for x in [self.paternal_surname, self.maternal_surname, self.given_names]
            if x
        )

    @property
    def age(self):
        from django.utils import timezone

        today = timezone.localdate()
        return (
            today.year
            - self.birth_date.year
            - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))
        )

    def __str__(self):
        return self.full_name


class ReviewEvent(models.Model):
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )
    action = models.CharField(max_length=40)
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class RateLimitAttempt(models.Model):
    key = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class FamilyMember(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="family_members")
    relationship = models.CharField(max_length=180)
    relationship_detail = models.CharField(max_length=1000, blank=True)
    full_name = models.CharField(max_length=180)
    occupation = models.CharField(max_length=1000, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    lives_with_employee = models.BooleanField()
    financially_dependent = models.BooleanField()

    class Meta:
        ordering = ["id"]

    @property
    def age(self):
        if not self.birth_date:
            return None
        from django.utils import timezone
        today = timezone.localdate()
        return today.year - self.birth_date.year - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))
