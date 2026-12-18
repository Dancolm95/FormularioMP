import hashlib
import logging
import os
import time
from datetime import timedelta
from pathlib import PurePath
from uuid import UUID, uuid4

from django.core.paginator import Paginator

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from .attachment_forms import ApplicantAttachmentsForm
from .attachment_storage import (
    AttachmentServiceUnavailable, AttachmentStore, MalwareDetected, S3_ERRORS, s3_error_code, scan_attachment,
)
from .exporting import build_export
from .forms import EMPLOYEE_DUPLICATE_MESSAGES, UNIFORM_FIELDS, EmployeeForm, PaymentForm
from .models import ApplicantAttachment, Employee, Location, PaymentAccount, RateLimitAttempt, ReviewEvent
from .supplemental_forms import SupplementalForm, FamilyMemberFormSet
from .supplemental import review_sections

logger = logging.getLogger(__name__)

EMPLOYEE_DUPLICATE_CONSTRAINTS = {
    "unique_employee_document": "document_number",
    "unique_employee_phone": "phone",
    "unique_employee_email_ci": "email",
}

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
        "Seguro de salud y pensión",
        [
            "health_plan",
            "pension_regime",
            "pension_commission",
            "cuspp",
            "essalud_vida",
        ],
    ),
    (
        "Tallas de uniforme",
        UNIFORM_FIELDS,
    ),
    (
        "Contacto de emergencia",
        ["emergency_name", "emergency_relationship", "emergency_phone"],
    ),
]


TEMPORARY_GROUPS = [
    ("Datos personales", EMPLOYEE_GROUPS[0][1] + ["phone", "email"]),
    ("Tallas de uniforme", UNIFORM_FIELDS),
    ("Contacto de emergencia", EMPLOYEE_GROUPS[-1][1]),
    ("Dirección", ["department", "province", "district", "address", "address_reference"]),
]


def grouped_fields(form, salary_form):
    if form.is_temporary:
        groups = [(title, [form[name] for name in fields]) for title, fields in TEMPORARY_GROUPS]
        groups.insert(1, ("Datos de pago", list(salary_form)))
        return groups
    return [
        (
            "Pensión" if title == "Seguro de salud y pensión" and "health_plan" not in form.fields else title,
            [form[name] for name in fields if name in form.fields],
        ) for title, fields in EMPLOYEE_GROUPS
    ]


def registration_errors(forms, formsets):
    errors = []
    for title, formset in formsets:
        if formset is None:
            continue
        errors.extend(("", title, str(error)) for error in formset.non_form_errors())
        forms += [
            (f"{title} {index + 1}", form)
            for index, form in enumerate(formset.forms)
            if not form.cleaned_data.get("DELETE", False)
        ]
    for title, form in forms:
        if form is None:
            continue
        for name, messages in form.errors.items():
            field = form[name] if name in form.fields else None
            target = (field.id_for_label or field.auto_id) if field and not field.is_hidden else ""
            label = f"{title}: {field.label}" if field else title
            errors.extend((target, label, str(message)) for message in messages)
    return errors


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


def registration_service_failure(registration_type, error):
    reference = uuid4().hex
    cause = error.__cause__ or error
    if isinstance(error, DatabaseError):
        service = "postgresql"
        detail = "No se completó la operación con PostgreSQL"
        code = getattr(cause, "sqlstate", None)
        message = "No pudimos guardar el registro en este momento. Intente nuevamente en unos minutos."
    else:
        service = error.service if isinstance(error, AttachmentServiceUnavailable) else "s3"
        detail = str(error) if isinstance(error, AttachmentServiceUnavailable) else "No se pudo iniciar el cliente S3"
        code = s3_error_code(cause)
        message = "No pudimos guardar los documentos en este momento. Intente nuevamente en unos minutos."
        if service == "clamav":
            message = "No pudimos verificar los archivos en este momento. Intente nuevamente en unos minutos."
    logger.warning("Error al guardar el registro. referencia=%s tipo=%s servicio=%s detalle=%s error=%s codigo=%s",
                   reference, registration_type, service, detail, type(cause).__name__, code or "-")
    return {"message": message, "reference": reference}


@never_cache
def register(request, registration_type=Employee.RegistrationType.PLANILLA):
    wants_json = request.method == "POST" and request.headers.get("Accept") == "application/json"
    try:
        return registration_form(request, registration_type, wants_json)
    except DatabaseError as error:
        if request.method != "POST":
            raise
        failure = registration_service_failure(registration_type, error)
        if wants_json:
            return JsonResponse(failure, status=503)
        return render(request, "onboarding/unavailable.html", {"failure": failure}, status=503)


def registration_form(request, registration_type, wants_json):
    employee = Employee(form_version=2, registration_type=registration_type)
    status = 200
    failure = None
    if request.method == "POST" and limited(request, "register", 10):
        if wants_json:
            return JsonResponse({"message": "Se alcanzó el límite de intentos. Espere unos minutos antes de volver a enviar."}, status=429)
        return render(request, "onboarding/limited.html", status=429)
    submitted = request.POST if request.method == "POST" else None
    employee_form = EmployeeForm(submitted, instance=employee, prefix="emp", public=True)
    salary_form = PaymentForm(submitted, prefix="salary")
    attachment_form = ApplicantAttachmentsForm(
        submitted, request.FILES if submitted is not None else None,
        prefix="attachments", document_type=submitted.get("emp-document_type", "") if submitted is not None else "",
        is_temporary=employee.is_temporary,
    )
    supplemental_form = None if employee.is_temporary else SupplementalForm(submitted, instance=employee, prefix="supp")
    family_members = None if employee.is_temporary else FamilyMemberFormSet(submitted, instance=employee, prefix="family")
    if request.method == "POST":
        supplemental_valid = True
        if supplemental_form is not None:
            supplemental_valid = supplemental_form.is_valid()
            family_members.register_family = supplemental_form.cleaned_data.get("register_family")
        valid = all(
            (
                employee_form.is_valid(),
                salary_form.is_valid(),
                attachment_form.is_valid(),
                supplemental_valid,
                family_members.is_valid() if family_members is not None else True,
            )
        )
        if valid:
            try:
                save_registration(employee_form, salary_form, supplemental_form, family_members, attachment_form.attachments)
            except MalwareDetected as error:
                attachment_form.add_error(error.category, "El archivo no superó el análisis de seguridad. Seleccione otra copia.")
            except DatabaseError as error:
                cause = error.__cause__ or error
                constraint = getattr(getattr(cause, "diag", None), "constraint_name", None)
                field = EMPLOYEE_DUPLICATE_CONSTRAINTS.get(constraint)
                if isinstance(error, IntegrityError) and field:
                    employee_form.add_error(field, ValidationError(EMPLOYEE_DUPLICATE_MESSAGES[field], code="duplicate"))
                else:
                    failure = registration_service_failure(registration_type, error)
            except (AttachmentServiceUnavailable, *S3_ERRORS) as error:
                failure = registration_service_failure(registration_type, error)
            else:
                if wants_json:
                    return JsonResponse({"redirect_url": reverse("thanks")})
                return redirect("thanks")
        duplicate_fields = [field for field in EMPLOYEE_DUPLICATE_MESSAGES if employee_form.has_error(field, "duplicate")]
        if duplicate_fields:
            logger.warning("Registro rechazado. tipo=%s motivo=datos_duplicados campos=%s",
                           registration_type, ",".join(duplicate_fields))
            status = 400
        elif failure:
            status = 503
        elif wants_json:
            status = 422
    errors = registration_errors(
        [("Colaborador", employee_form), ("Cuenta de sueldo", salary_form), ("Adjuntos", attachment_form),
         ("Información adicional", supplemental_form)],
        [("Familiar", family_members)],
    ) if submitted is not None else []
    if wants_json:
        return JsonResponse({
            "errors": [{"target": target, "label": label, "message": message} for target, label, message in errors],
            **(failure or {}),
        }, status=status)
    return render(
        request,
        "onboarding/register.html",
        {
            "employee_form": employee_form,
            "salary_form": salary_form,
            "attachment_form": attachment_form,
            "failure": failure,
            "files_need_reselection": bool(request.FILES) if submitted is not None else False,
            "supplemental_form": supplemental_form,
            "supplemental_groups": supplemental_form.groups() if supplemental_form is not None else [],
            "family_members": family_members,
            "employee_groups": grouped_fields(employee_form, salary_form),
            "registration_errors": errors,
        }, status=status,
    )


def save_registration(employee_form, salary_form, supplemental_form, family_members, attachments):
    for attachment in attachments:
        scan_attachment(attachment)
    employee = employee_form.instance
    store = AttachmentStore()
    uploaded = store.upload(employee, attachments)
    try:
        with transaction.atomic():
            employee_form.save()
            if supplemental_form is not None:
                supplemental_form.save()
                family_members.instance = employee
                family_members.save()
            salary = salary_form.save(commit=False)
            salary.employee, salary.kind = employee, PaymentAccount.Kind.SALARY
            salary.save()
            ReviewEvent.objects.create(employee=employee, action="envío público")
            ApplicantAttachment.objects.bulk_create(uploaded)
    except IntegrityError:
        store.discard(uploaded)
        raise
    except DatabaseError:
        # A lost connection during COMMIT may leave a complete registration.
        try:
            confirmed = ApplicantAttachment.objects.filter(pk__in=[item.pk for item in uploaded]).exists()
        except DatabaseError:
            logger.warning("No se pudo verificar la transacción de adjuntos (%s)", employee.pk)
        else:
            if confirmed:
                return
            store.discard(uploaded)
        raise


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


HR_PAGE_SIZE = 200


@staff_required
def hr_list(request):
    items = Employee.objects.all()
    status = request.GET.get("estado", "")
    if status in Employee.Status.values:
        items = items.filter(status=status)
    registration_type = request.GET.get("tipo", "")
    if registration_type in Employee.RegistrationType.values:
        items = items.filter(registration_type=registration_type)
    query = request.GET.get("q", "").strip()[:100]
    if query:
        items = items.filter(
            Q(document_number__icontains=query)
            | Q(given_names__icontains=query)
            | Q(paternal_surname__icontains=query)
            | Q(maternal_surname__icontains=query)
        )
    pages = Paginator(items.order_by("-created_at", "pk"), HR_PAGE_SIZE)
    return render(
        request,
        "onboarding/hr_list.html",
        {
            "items": pages.get_page(request.GET.get("page")),
            "status": status,
            "registration_type": registration_type,
            "query": query,
            "total": pages.count,
            "view_statuses": Employee.Status.choices,
            "registration_types": Employee.RegistrationType.choices,
        },
    )


@staff_required
def hr_detail(request, pk):
    employee = get_object_or_404(
        Employee.objects.prefetch_related("accounts", "family_members", "events__actor", "attachments"),
        pk=pk,
    )
    temporary_sections = [
        (title, [(EmployeeForm.base_fields[name].label, getattr(employee, name)) for name in fields])
        for title, fields in TEMPORARY_GROUPS
    ] if employee.is_temporary else []
    attachments = list(employee.attachments.all())
    photo = next((item for item in attachments if item.category == ApplicantAttachment.Category.PHOTO), None)
    return render(request, "onboarding/hr_detail.html", {
        "employee": employee,
        "photo": photo,
        "documents": [item for item in attachments if item.category != ApplicantAttachment.Category.PHOTO],
        "temporary_sections": temporary_sections,
        "supplemental_sections": [] if employee.is_temporary else review_sections(employee),
    })


@staff_required
@require_safe
def hr_download_attachment(request, pk, attachment_id):
    attachment = get_object_or_404(ApplicantAttachment, pk=attachment_id, employee_id=pk)
    return attachment_response(attachment, as_attachment=True)


@staff_required
@require_safe
def hr_preview_photo(request, pk, attachment_id):
    attachment = get_object_or_404(
        ApplicantAttachment, pk=attachment_id, employee_id=pk, category=ApplicantAttachment.Category.PHOTO,
        content_type__in=("image/jpeg", "image/png"),
    )
    return attachment_response(attachment, as_attachment=False)


def attachment_response(attachment, *, as_attachment):
    try:
        stored = AttachmentStore().download(attachment)
    except (AttachmentServiceUnavailable, *S3_ERRORS) as error:
        if s3_error_code(error) in ("NoSuchKey", "404"):
            logger.warning("Falta un archivo de la ficha (%s)", attachment.pk)
            raise Http404("El archivo no está disponible.") from error
        logger.warning("No se pudo recuperar un adjunto (%s)", attachment.pk)
        return HttpResponse("El archivo no está disponible en este momento. Intente nuevamente.", status=503)
    if stored.get("ContentLength") != attachment.size:
        stored["Body"].close()
        logger.warning("El tamaño del objeto no coincide con el adjunto (%s)", attachment.pk)
        return HttpResponse("El archivo no está disponible en este momento.", status=503)
    extension = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}[attachment.content_type]
    stem = "".join(char for char in PurePath(attachment.original_name).stem if char.isprintable()).strip(". ")
    response = FileResponse(stored["Body"], as_attachment=as_attachment, filename=f"{stem or attachment.category}{extension}",
                            content_type=attachment.content_type)
    response["Content-Length"] = attachment.size
    response["Cache-Control"] = "private, no-store"
    return response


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
    result["family_members"] = [
        {field.name: str(getattr(member, field.name)) for field in member._meta.fields if field.name != "employee"}
        for member in employee.family_members.order_by("id")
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
    cts_form = None if employee.is_temporary else PaymentForm(
        request.POST or None, instance=cts, prefix="cts", optional=True
    )
    supplemental_form = None if employee.is_temporary else SupplementalForm(request.POST or None, instance=employee, prefix="supp")
    family_members = None if employee.is_temporary else FamilyMemberFormSet(request.POST or None, instance=employee, prefix="family")
    if request.method == "POST":
        supplemental_valid = True
        if supplemental_form is not None:
            supplemental_valid = supplemental_form.is_valid()
            family_members.register_family = supplemental_form.cleaned_data.get("register_family")
        valid = all(
            (
                employee_form.is_valid(),
                salary_form.is_valid(),
                cts_form.is_valid() if cts_form is not None else True,
                supplemental_valid,
                family_members.is_valid() if family_members is not None else True,
            )
        )
        if (
            valid
            and not employee.is_temporary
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
                    if supplemental_form is not None:
                        supplemental_form.save()
                        family_members.save()
                    for kind, form, existing in (
                        (PaymentAccount.Kind.SALARY, salary_form, salary),
                        (PaymentAccount.Kind.CTS, cts_form, cts),
                    ):
                        if form is None:
                            continue
                        if kind == PaymentAccount.Kind.CTS and not form.has_account:
                            if existing:
                                existing.delete()
                            continue
                        account = form.save(commit=False)
                        account.employee, account.kind = employee, kind
                        account.save()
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
                    "No se pudieron guardar los cambios. Revise documento, teléfono y correo duplicados.",
                )
    return render(
        request,
        "onboarding/hr_edit.html",
        {
            "employee": employee,
            "employee_form": employee_form,
            "salary_form": salary_form,
            "cts_form": cts_form,
            "supplemental_form": supplemental_form,
            "supplemental_groups": supplemental_form.groups() if supplemental_form is not None else [],
            "family_members": family_members,
            "employee_groups": grouped_fields(employee_form, salary_form),
            "registration_errors": registration_errors(
                [("Colaborador", employee_form), ("Cuenta de sueldo", salary_form),
                 ("Cuenta CTS", cts_form), ("Información adicional", supplemental_form)],
                [("Familiar", family_members)],
            ) if request.method == "POST" else [],
        },
    )


@staff_required
@require_POST
@transaction.atomic
def hr_status(request, pk):
    employee = get_object_or_404(Employee.objects.select_for_update(), pk=pk)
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


@staff_required
@require_POST
def export_xlsx(request, registration_type=Employee.RegistrationType.PLANILLA):
    ids = request.POST.getlist("ids")
    if not 1 <= len(ids) <= HR_PAGE_SIZE:
        messages.error(request, f"Seleccione entre 1 y {HR_PAGE_SIZE} colaboradores.")
        return redirect("rrhh_list")
    try:
        selected = [UUID(value) for value in ids]
    except ValueError:
        messages.error(request, "La selección no es válida. Vuelva a marcar las filas.")
        return redirect("rrhh_list")

    relations = ["accounts"]
    if registration_type == Employee.RegistrationType.PLANILLA:
        relations.append("family_members")
    employees = list(
        Employee.objects.filter(pk__in=selected, registration_type=registration_type)
        .order_by("created_at", "pk")
        .prefetch_related(*relations)
    )
    if len(employees) != len(ids):
        messages.error(request, "Revise la selección. Hay registros repetidos, de otro tipo o que ya no existen.")
        return redirect("rrhh_list")

    response = HttpResponse(
        build_export(registration_type, employees),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    filename = "altas_temporales.xlsx" if registration_type == Employee.RegistrationType.TEMPORAL else "altas_colaboradores.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response
