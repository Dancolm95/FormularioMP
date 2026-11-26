import hashlib
import io
import os
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from .forms import DependentFormSet, EmployeeForm, PaymentForm
from .models import Employee, Location, PaymentAccount, RateLimitAttempt, ReviewEvent

EMPLOYEE_GROUPS = [
    (
        "Identidad",
        [
            "document_type",
            "document_number",
            "paternal_surname",
            "maternal_surname",
            "given_names",
            "sex",
            "nationality",
            "birth_date",
            "marital_status",
        ],
    ),
    (
        "Contacto y domicilio",
        [
            "phone",
            "email",
            "department",
            "province",
            "district",
            "address",
            "address_reference",
        ],
    ),
    (
        "Estudios · opcional",
        [
            "education_level",
            "career",
            "institution",
            "training_center_type",
            "graduation_year",
        ],
    ),
    (
        "Salud y pensión",
        [
            "health_plan",
            "pension_regime",
            "pension_commission",
            "cuspp",
            "essalud_vida",
            "disability",
        ],
    ),
    (
        "Tallas de uniforme",
        ["shirt_size", "jacket_size", "glove_size", "pants_size", "shoe_size"],
    ),
    (
        "Contacto de emergencia",
        ["emergency_name", "emergency_relationship", "emergency_phone"],
    ),
]


def grouped_fields(form):
    return [
        (title, [form[name] for name in fields]) for title, fields in EMPLOYEE_GROUPS
    ]


def home(request):
    return redirect("register")


def staff_required(view):
    return user_passes_test(
        lambda u: u.is_authenticated and u.is_staff, login_url="rrhh_login"
    )(view)


def limited(request, scope, limit, include_ip=True):
    ip = request.META.get("REMOTE_ADDR", "unknown")
    if os.getenv("DJANGO_TRUST_PROXY", "0") == "1":
        ip = request.META.get("HTTP_X_FORWARDED_FOR", ip).split(",")[0].strip()
    raw = f"{settings.SECRET_KEY}:{scope}:{ip if include_ip else ''}"
    key = hashlib.sha256(raw.encode()).hexdigest()
    since = timezone.now() - timedelta(minutes=15)
    RateLimitAttempt.objects.create(key=key)
    return (
        RateLimitAttempt.objects.filter(key=key, created_at__gte=since).count() > limit
    )


def register(request):
    employee = Employee()
    if request.method == "POST" and limited(request, "register", 10):
        return render(request, "onboarding/limited.html", status=429)
    if request.method == "POST":
        doc_type = request.POST.get("emp-document_type", "")
        doc_number = "".join(
            request.POST.get("emp-document_number", "").upper().split()
        )
        if (
            doc_type
            and doc_number
            and Employee.objects.filter(
                document_type=doc_type, document_number=doc_number
            ).exists()
        ):
            return render(request, "onboarding/unavailable.html", status=400)
    employee_form = EmployeeForm(request.POST or None, instance=employee, prefix="emp")
    salary_form = PaymentForm(request.POST or None, prefix="salary")
    cts_form = PaymentForm(request.POST or None, prefix="cts", optional=True)
    dependents = DependentFormSet(request.POST or None, instance=employee, prefix="dep")
    if request.method == "POST":
        valid = all(
            (
                employee_form.is_valid(),
                salary_form.is_valid(),
                cts_form.is_valid(),
                dependents.is_valid(),
            )
        )
        if valid:
            try:
                with transaction.atomic():
                    employee = employee_form.save()
                    salary = salary_form.save(commit=False)
                    salary.employee, salary.kind = employee, PaymentAccount.Kind.SALARY
                    salary.save()
                    if cts_form.has_account:
                        cts = cts_form.save(commit=False)
                        cts.employee, cts.kind = employee, PaymentAccount.Kind.CTS
                        cts.save()
                    dependents.instance = employee
                    dependents.save()
                    ReviewEvent.objects.create(
                        employee=employee, action="envío público"
                    )
                return redirect("thanks")
            except IntegrityError:
                return render(request, "onboarding/unavailable.html", status=400)
    return render(
        request,
        "onboarding/register.html",
        {
            "employee_form": employee_form,
            "salary_form": salary_form,
            "cts_form": cts_form,
            "dependents": dependents,
            "employee_groups": grouped_fields(employee_form),
        },
    )


def thanks(request):
    return render(request, "onboarding/thanks.html")


def locations(request):
    department = request.GET.get("department", "")
    province = request.GET.get("province", "")
    if not department:
        values = (
            Location.objects.order_by("department")
            .values_list("department", flat=True)
            .distinct()
        )
    elif not province:
        values = (
            Location.objects.filter(department=department)
            .order_by("province")
            .values_list("province", flat=True)
            .distinct()
        )
    else:
        values = (
            Location.objects.filter(department=department, province=province)
            .order_by("district")
            .values_list("district", flat=True)
            .distinct()
        )
    return JsonResponse({"values": list(values)})


def hr_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("rrhh_list")
    if request.method == "POST" and (
        limited(request, "login-ip", 20)
        or limited(
            request,
            "login-user:" + request.POST.get("username", ""),
            5,
            include_ip=False,
        )
    ):
        return render(request, "onboarding/limited.html", status=429)
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if user.is_staff:
            login(request, user)
            now = int(time.time())
            request.session["hr_login_at"] = now
            request.session["hr_last_seen"] = now
            return redirect("rrhh_list")
        form.add_error(None, "No tiene acceso al panel de RR. HH.")
    return render(request, "onboarding/login.html", {"form": form})


@require_POST
def hr_logout(request):
    logout(request)
    return redirect("rrhh_login")


@staff_required
def hr_list(request):
    items = Employee.objects.all()
    status = request.GET.get("estado", "")
    if status in Employee.Status.values:
        items = items.filter(status=status)
    query = request.GET.get("q", "").strip()[:100]
    if query:
        items = items.filter(
            Q(document_number__icontains=query)
            | Q(given_names__icontains=query)
            | Q(paternal_surname__icontains=query)
            | Q(maternal_surname__icontains=query)
        )
    return render(
        request,
        "onboarding/hr_list.html",
        {
            "items": items[:200],
            "status": status,
            "query": query,
            "total": items.count(),
            "view_statuses": Employee.Status.choices,
        },
    )


@staff_required
def hr_detail(request, pk):
    employee = get_object_or_404(
        Employee.objects.prefetch_related("accounts", "dependents", "events__actor"),
        pk=pk,
    )
    return render(request, "onboarding/hr_detail.html", {"employee": employee})


def snapshot(employee):
    fields = [
        f.name
        for f in Employee._meta.fields
        if f.name not in ("created_at", "updated_at")
    ]
    result = {name: str(getattr(employee, name)) for name in fields}
    result["accounts"] = [
        {
            name: str(getattr(account, name))
            for name in (
                "kind",
                "bank",
                "account_type",
                "account_number",
                "cci",
                "currency",
            )
        }
        for account in employee.accounts.order_by("kind")
    ]
    result["dependents"] = [
        {
            name: str(getattr(dep, name))
            for name in (
                "document_type",
                "document_number",
                "paternal_surname",
                "maternal_surname",
                "given_names",
                "birth_date",
                "relationship",
                "supporting_document",
            )
        }
        for dep in employee.dependents.order_by("id")
    ]
    return result


@staff_required
def hr_edit(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    before = snapshot(employee) if request.method == "POST" else None
    salary = employee.accounts.filter(kind=PaymentAccount.Kind.SALARY).first()
    cts = employee.accounts.filter(kind=PaymentAccount.Kind.CTS).first()
    employee_form = EmployeeForm(request.POST or None, instance=employee, prefix="emp")
    salary_form = PaymentForm(request.POST or None, instance=salary, prefix="salary")
    cts_form = PaymentForm(
        request.POST or None, instance=cts, prefix="cts", optional=True
    )
    dependents = DependentFormSet(request.POST or None, instance=employee, prefix="dep")
    if request.method == "POST":
        valid = all(
            (
                employee_form.is_valid(),
                salary_form.is_valid(),
                cts_form.is_valid(),
                dependents.is_valid(),
            )
        )
        if (
            valid
            and employee.status == Employee.Status.APPROVED
            and "AFP" in employee_form.cleaned_data["pension_regime"].upper()
        ):
            for field in ("cuspp", "pension_commission"):
                if not employee_form.cleaned_data.get(field):
                    employee_form.add_error(
                        field, "Un registro aprobado necesita este dato AFP."
                    )
            valid = not employee_form.errors
        if valid:
            try:
                with transaction.atomic():
                    employee_form.save()
                    for kind, form, existing in (
                        (PaymentAccount.Kind.SALARY, salary_form, salary),
                        (PaymentAccount.Kind.CTS, cts_form, cts),
                    ):
                        if kind == PaymentAccount.Kind.CTS and not form.has_account:
                            if existing:
                                existing.delete()
                            continue
                        account = form.save(commit=False)
                        account.employee, account.kind = employee, kind
                        account.save()
                    dependents.save()
                    employee.refresh_from_db()
                    after = snapshot(employee)
                    changes = {
                        k: {"antes": before.get(k), "después": v}
                        for k, v in after.items()
                        if before.get(k) != v
                    }
                    if changes:
                        ReviewEvent.objects.create(
                            employee=employee,
                            actor=request.user,
                            action="edición",
                            changes=changes,
                        )
                messages.success(request, "Cambios guardados.")
                return redirect("rrhh_detail", pk=pk)
            except IntegrityError:
                employee_form.add_error(
                    None,
                    "No se pudieron guardar los cambios. Revise documentos duplicados.",
                )
    return render(
        request,
        "onboarding/hr_edit.html",
        {
            "employee": employee,
            "employee_form": employee_form,
            "salary_form": salary_form,
            "cts_form": cts_form,
            "dependents": dependents,
            "employee_groups": grouped_fields(employee_form),
        },
    )


@staff_required
@require_POST
def hr_status(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    desired = request.POST.get("status", "")
    note = request.POST.get("note", "").strip()[:4000]
    if desired not in Employee.Status.values:
        messages.error(request, "Estado no válido.")
    elif desired == Employee.Status.OBSERVED and not note:
        messages.error(request, "Indique el motivo de la observación.")
    elif (
        desired == Employee.Status.APPROVED
        and employee.is_afp
        and (not employee.cuspp or not employee.pension_commission)
    ):
        messages.error(
            request, "Complete CUSPP y tipo de comisión AFP antes de aprobar."
        )
    elif (
        desired == Employee.Status.APPROVED
        and not employee.accounts.filter(kind=PaymentAccount.Kind.SALARY).exists()
    ):
        messages.error(request, "Complete la cuenta de sueldo antes de aprobar.")
    else:
        old = employee.status
        employee.status = desired
        employee.review_note = note
        employee.approved_at = (
            timezone.now() if desired == Employee.Status.APPROVED else None
        )
        employee.save(
            update_fields=["status", "review_note", "approved_at", "updated_at"]
        )
        ReviewEvent.objects.create(
            employee=employee,
            actor=request.user,
            action="cambio de estado",
            changes={"estado": {"antes": old, "después": desired}, "nota": note},
        )
        messages.success(request, "Estado actualizado.")
    return redirect("rrhh_detail", pk=pk)


def safe_excel(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def append_row(sheet, values):
    result = []
    for value in values:
        value = safe_excel(value)
        cell = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            cell.number_format = "@"
        result.append(cell)
    sheet.append(result)


@staff_required
def export_xlsx(request):
    workbook = Workbook(write_only=True)
    people = workbook.create_sheet("Colaboradores")
    accounts = workbook.create_sheet("Cuentas")
    dependents = workbook.create_sheet("Derechohabientes")
    append_row(
        people,
        [
            "ID",
            "Estado",
            "Fecha de envío",
            "Fecha de aprobación",
            "Tipo documento",
            "Número documento",
            "Apellido paterno",
            "Apellido materno",
            "Nombres",
            "Nombre completo",
            "Sexo",
            "Nacionalidad",
            "Nacimiento",
            "Edad",
            "Mes cumpleaños",
            "Estado civil",
            "Teléfono",
            "Correo",
            "Situación educativa",
            "Carrera",
            "Institución",
            "Tipo centro",
            "Año egreso",
            "Plan salud",
            "Régimen pensionario",
            "Comisión AFP",
            "CUSPP",
            "EsSalud +Vida",
            "Discapacidad",
            "Departamento",
            "Provincia",
            "Distrito",
            "Dirección",
            "Referencia",
            "Talla polo",
            "Talla casaca/chaleco",
            "Talla guantes",
            "Talla pantalón",
            "Talla zapatos",
            "Contacto emergencia",
            "Parentesco emergencia",
            "Teléfono emergencia",
            "Nota RR. HH.",
        ],
    )
    append_row(
        accounts,
        [
            "ID",
            "ID colaborador",
            "Estado colaborador",
            "Tipo pago",
            "Banco",
            "Tipo cuenta",
            "Número cuenta",
            "CCI",
            "Moneda",
            "Activo",
        ],
    )
    append_row(
        dependents,
        [
            "ID",
            "ID colaborador",
            "Estado colaborador",
            "Tipo documento",
            "Número documento",
            "Apellido paterno",
            "Apellido materno",
            "Nombres",
            "Nombre completo",
            "Sexo",
            "Nacionalidad",
            "Nacimiento",
            "Edad",
            "Vínculo familiar",
            "Documento sustento",
            "Plan salud",
            "Discapacidad",
            "Departamento",
            "Provincia",
            "Distrito",
            "Dirección",
            "Referencia",
            "Activo",
        ],
    )
    for person in (
        Employee.objects.order_by("created_at")
        .prefetch_related("accounts", "dependents")
        .iterator(chunk_size=100)
    ):
        append_row(
            people,
            [
                str(person.id),
                person.status,
                timezone.localtime(person.created_at).replace(tzinfo=None),
                timezone.localtime(person.approved_at).replace(tzinfo=None)
                if person.approved_at
                else None,
                person.document_type,
                person.document_number,
                person.paternal_surname,
                person.maternal_surname,
                person.given_names,
                person.full_name,
                person.sex,
                person.nationality,
                person.birth_date,
                person.age,
                person.birthday_month,
                person.marital_status,
                person.phone,
                person.email,
                person.education_level,
                person.career,
                person.institution,
                person.training_center_type,
                person.graduation_year,
                person.health_plan,
                person.pension_regime,
                person.pension_commission,
                person.cuspp,
                "Sí" if person.essalud_vida else "No",
                "Sí" if person.disability else "No",
                person.department,
                person.province,
                person.district,
                person.address,
                person.address_reference,
                person.shirt_size,
                person.jacket_size,
                person.glove_size,
                person.pants_size,
                person.shoe_size,
                person.emergency_name,
                person.emergency_relationship,
                person.emergency_phone,
                person.review_note,
            ],
        )
        for account in person.accounts.all():
            append_row(
                accounts,
                [
                    str(account.id),
                    str(person.id),
                    person.status,
                    account.kind,
                    account.bank,
                    account.account_type,
                    account.account_number,
                    account.cci,
                    account.currency,
                    "Sí" if account.active else "No",
                ],
            )
        for dep in person.dependents.all():
            append_row(
                dependents,
                [
                    str(dep.id),
                    str(person.id),
                    person.status,
                    dep.document_type,
                    dep.document_number,
                    dep.paternal_surname,
                    dep.maternal_surname,
                    dep.given_names,
                    dep.full_name,
                    dep.sex,
                    dep.nationality,
                    dep.birth_date,
                    dep.age,
                    dep.relationship,
                    dep.supporting_document,
                    dep.health_plan,
                    "Sí" if dep.disability else "No",
                    dep.department,
                    dep.province,
                    dep.district,
                    dep.address,
                    dep.address_reference,
                    "Sí" if dep.active else "No",
                ],
            )
    output = io.BytesIO()
    workbook.save(output)
    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="altas_colaboradores.xlsx"'
    response["Cache-Control"] = "no-store"
    return response
