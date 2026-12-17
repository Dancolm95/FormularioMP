from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO, StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from botocore.exceptions import ClientError, ReadTimeoutError
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import OperationalError, close_old_connections
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from . import tests as fixtures
from . import views
from .attachment_forms import MIB, ValidatedAttachment
from .attachment_storage import ATTACHMENTS_PREFIX, AttachmentServiceUnavailable, MalwareDetected, scan_attachment
from .models import ApplicantAttachment, CatalogOption, Employee, PaymentAccount, ReviewEvent
from .test_attachment_helpers import RegistrationUploadsMixin, pdf_content, required_documents, uploaded_pdf, uploaded_photo


class ApplicantAttachmentTests(RegistrationUploadsMixin, TestCase):
    setUpTestData = classmethod(fixtures.RegistrationFlowTests.setUpTestData.__func__)
    payload = fixtures.RegistrationFlowTests.payload

    def submit(self, files, *, route="register", **data):
        return self.client.post(reverse(route), {**self.payload(), **data, **files})

    def test_planilla_files_are_linked_and_staff_download_is_private(self):
        files = required_documents()
        files["attachments-cul"] = uploaded_pdf("cul.pdf")
        files["attachments-children"] = [uploaded_pdf("hijo-1.pdf"), uploaded_pdf("hijo-2.pdf")]
        files["attachments-spouse"] = uploaded_pdf("conyuge.pdf")
        self.assertRedirects(self.submit(files), reverse("thanks"))
        person = Employee.objects.get()
        self.assertCountEqual(person.attachments.values_list("category", flat=True),
                              ["identity", "identity_reverse", "cv", "cul", "photo", "children", "children", "spouse"])
        cv = person.attachments.get(category="cv")
        self.assertEqual(cv.content_type, "application/pdf")
        self.assertEqual(cv.size, len(pdf_content()))
        self.assertNotIn(cv.original_name, cv.object_key)
        self.assertEqual(self.scan_attachment.call_count, 8)
        self.assertEqual(self.object_store.put_object.call_count, 8)
        url = reverse("rrhh_download_attachment", args=[person.pk, cv.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(get_user_model().objects.create_user(username="sin-permisos"))
        self.assertEqual(self.client.get(url).status_code, 302)
        self.object_store.get_object.assert_not_called()

        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("rrhh_detail", args=[person.pk])), url)
        self.assertEqual(self.client.get(reverse("rrhh_download_attachment", args=[uuid4(), cv.pk])).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 405)
        self.object_store.get_object.return_value = {"Body": BytesIO(pdf_content()), "ContentLength": cv.size}
        download = self.client.get(url)
        self.assertEqual(download["Content-Disposition"], 'attachment; filename="cv.pdf"')
        self.assertEqual(download["Cache-Control"], "private, no-store")
        self.assertEqual(b"".join(download.streaming_content), pdf_content())
        self.object_store.get_object.side_effect = ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        self.assertEqual(self.client.get(url).status_code, 404)
        self.object_store.get_object.side_effect = ReadTimeoutError(endpoint_url="http://storage:8333")
        self.assertContains(self.client.get(url), "Intente nuevamente", status_code=503)

    def test_photo_preview_requires_staff_and_the_matching_employee_and_photo(self):
        self.assertRedirects(self.submit(required_documents()), reverse("thanks"))
        person = Employee.objects.get()
        photo = person.attachments.get(category="photo")
        url = reverse("rrhh_preview_photo", args=[person.pk, photo.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(get_user_model().objects.create_user(username="sin-acceso-a-fotos"))
        self.assertEqual(self.client.get(url).status_code, 302)
        self.object_store.get_object.assert_not_called()
        self.client.force_login(self.staff)
        detail = self.client.get(reverse("rrhh_detail", args=[person.pk]))
        self.assertContains(detail, url)
        self.assertContains(detail, reverse("rrhh_download_attachment", args=[person.pk, photo.pk]))
        self.assertEqual(self.client.get(reverse("rrhh_preview_photo", args=[uuid4(), photo.pk])).status_code, 404)
        cv = person.attachments.get(category="cv")
        self.assertEqual(self.client.get(reverse("rrhh_preview_photo", args=[person.pk, cv.pk])).status_code, 404)
        image = uploaded_photo().read()
        self.object_store.get_object.return_value = {"Body": BytesIO(image), "ContentLength": photo.size}
        preview = self.client.get(url)
        self.assertEqual(preview["Content-Type"], "image/png")
        self.assertEqual(preview["Content-Disposition"], 'inline; filename="foto.png"')
        self.assertEqual(preview["Cache-Control"], "private, no-store")
        self.assertEqual(b"".join(preview.streaming_content), image)
        photo.delete()
        self.assertContains(self.client.get(reverse("rrhh_detail", args=[person.pk])), "Sin foto registrada")
        self.assertEqual(self.client.get(reverse("rrhh_edit", args=[person.pk])).status_code, 200)

    def test_temporal_requires_both_dni_sides_and_cv_but_cul_is_optional(self):
        files = required_documents()
        files.pop("attachments-identity_reverse")
        files.pop("attachments-cv")
        response = self.submit(files, route="register_temporary")
        self.assertEqual(set(response.context["attachment_form"].errors), {"identity_reverse", "cv"})
        self.assertFalse(Employee.objects.exists())
        self.object_store.put_object.assert_not_called()
        response = self.submit(required_documents(), route="register_temporary")
        self.assertRedirects(response, reverse("thanks"))
        self.assertCountEqual(ApplicantAttachment.objects.values_list("category", flat=True),
                              ["identity", "identity_reverse", "cv", "photo"])

    def test_planilla_accepts_registration_without_cul(self):
        form = self.client.get(reverse("register"))
        self.assertContains(form, "Certificado Único Laboral (CUL) (opcional)")
        self.assertNotIn("required", form.context["attachment_form"]["cul"].as_widget())
        self.assertRedirects(self.submit(required_documents()), reverse("thanks"))
        self.assertCountEqual(ApplicantAttachment.objects.values_list("category", flat=True),
                              ["identity", "identity_reverse", "cv", "photo"])

    def test_both_routes_require_each_dni_side_and_a_valid_photo(self):
        for route in ("register", "register_temporary"):
            for category in ("identity", "identity_reverse", "photo"):
                with self.subTest(route=route, missing=category):
                    files = required_documents()
                    files.pop(f"attachments-{category}")
                    response = self.client.post(reverse(route), {**self.payload(), **files}, HTTP_ACCEPT="application/json")
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual([item["target"] for item in response.json()["errors"]], [f"id_attachments-{category}"])
            files = required_documents()
            files["attachments-photo"] = uploaded_pdf("foto.png")
            self.assertIn("JPG o PNG", self.submit(files, route=route).context["attachment_form"].errors["photo"][0])
            files = required_documents()
            files["attachments-photo"] = SimpleUploadedFile("foto.png", b"0" * (5 * MIB + 1))
            self.assertIn("5 MiB", self.submit(files, route=route).context["attachment_form"].errors["photo"][0])
        self.scan_attachment.assert_not_called()

    def test_json_marks_all_duplicate_fields_before_scanning_and_accepts_correction(self):
        self.assertRedirects(self.submit(required_documents()), reverse("thanks"))
        data = self.payload()
        data.update({"emp-phone": "+51 999 888 777", "emp-email": "ANA@EXAMPLE.TEST"})
        self.scan_attachment.reset_mock()
        self.object_store.put_object.reset_mock()
        response = self.client.post(reverse("register_temporary"), {**data, **required_documents()}, HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertCountEqual([error["target"] for error in response.json()["errors"]],
                              ["id_emp-document_number", "id_emp-phone", "id_emp-email"])
        self.assertNotIn(data["emp-email"], response.content.decode())
        self.scan_attachment.assert_not_called()
        self.object_store.put_object.assert_not_called()
        data.update({"emp-document_number": "23456789", "emp-phone": "977665544", "emp-email": "otra@example.test"})
        response = self.client.post(reverse("register_temporary"), {**data, **required_documents()}, HTTP_ACCEPT="application/json")
        self.assertEqual(response.json(), {"redirect_url": reverse("thanks")})
        self.assertEqual(Employee.objects.count(), 2)

    def test_planilla_caps_children_documents(self):
        files = required_documents()
        files["attachments-children"] = [uploaded_pdf(f"{index}.pdf") for index in range(11)]
        response = self.submit(files)
        self.assertEqual(set(response.context["attachment_form"].errors), {"children"})
        self.object_store.put_object.assert_not_called()

    def test_passport_accepts_one_image_using_its_real_content_type(self):
        CatalogOption.objects.create(category="document_type", label="Pasaporte")
        image = BytesIO()
        Image.new("RGB", (5, 5), "white").save(image, "PNG")
        files = required_documents("Pasaporte")
        files["attachments-identity"] = SimpleUploadedFile("pasaporte.pdf", image.getvalue(), "application/pdf")
        response = self.submit(files, route="register_temporary", **{"emp-document_type": "Pasaporte"})
        self.assertRedirects(response, reverse("thanks"))
        person = Employee.objects.get()
        self.assertFalse(person.attachments.filter(category="identity_reverse").exists())
        self.assertEqual(person.attachments.get(category="identity").content_type, "image/png")

    def test_invalid_pdf_duplicates_and_limits_prevent_scanning(self):
        files = required_documents()
        files["attachments-cv"] = SimpleUploadedFile("cv.pdf", b"%PDF-1.7\ncontenido incompleto", "application/pdf")
        files["attachments-identity"] = [uploaded_pdf("uno.pdf"), uploaded_pdf("dos.pdf")]
        files["attachments-spouse"] = SimpleUploadedFile("grande.pdf", b"0" * (5 * MIB + 1))
        response = self.submit(files)
        self.assertEqual(set(response.context["attachment_form"].errors), {"cv", "identity", "spouse"})
        self.scan_attachment.assert_not_called()

        files = required_documents()
        files["attachments-children"] = [SimpleUploadedFile(f"grande-{i}.pdf", b"0" * (5 * MIB)) for i in range(10)]
        response = self.submit(files)
        self.assertContains(response, "supera los 50 MiB")
        self.object_store.put_object.assert_not_called()

    def test_body_limit_applies_before_processing_the_form(self):
        response = self.client.generic("POST", reverse("register"), b"", CONTENT_LENGTH=str(53 * MIB))
        self.assertContains(response, "Los adjuntos superan el tamaño permitido", status_code=413)
        self.assertFalse(Employee.objects.exists())

    def test_malware_or_unavailable_scanner_blocks_storage_and_registration(self):
        self.scan_attachment.side_effect = MalwareDetected("identity")
        self.assertContains(self.submit(required_documents()), "no superó el análisis de seguridad")
        self.scan_attachment.side_effect = AttachmentServiceUnavailable("ClamAV no respondió", service="clamav")
        with self.assertLogs("onboarding.views", level="WARNING") as logs:
            response = self.submit(required_documents())
        self.assertContains(response, "No pudimos verificar los archivos", status_code=503)
        self.assertContains(response, response.context["failure"]["reference"], status_code=503)
        self.assertFalse(response.context["registration_errors"])
        self.assertIn(response.context["failure"]["reference"], logs.output[0])
        self.assertIn("servicio=clamav", logs.output[0])
        self.assertIn("detalle=ClamAV no respondió", logs.output[0])
        self.object_store.put_object.assert_not_called()
        self.assertFalse(Employee.objects.exists())

    def test_partial_upload_is_cleaned_and_the_request_can_be_retried(self):
        self.object_store.put_object.side_effect = [{}, ReadTimeoutError(endpoint_url="http://storage:8333")]
        with self.assertLogs("onboarding.views", level="WARNING") as logs:
            self.assertEqual(self.submit(required_documents()).status_code, 503)
        self.assertIn("detalle=No se completó la carga en S3 error=ReadTimeoutError", logs.output[0])
        attempted = [call.kwargs["Key"] for call in self.object_store.put_object.call_args_list]
        self.assertEqual([call.kwargs["Key"] for call in self.object_store.delete_object.call_args_list], attempted)
        self.assertFalse(Employee.objects.exists())
        self.assertFalse(ApplicantAttachment.objects.exists())
        self.object_store.put_object.side_effect = None
        self.assertRedirects(self.submit(required_documents()), reverse("thanks"))

    def test_database_error_rolls_back_and_removes_uploaded_objects(self):
        with patch("onboarding.views.ReviewEvent.objects.create", side_effect=OperationalError("fallo de prueba")):
            with self.assertLogs("onboarding.views", level="WARNING") as logs:
                self.assertEqual(self.submit(required_documents()).status_code, 503)
        self.assertIn("servicio=postgresql", logs.output[0])
        self.assertIn("error=OperationalError", logs.output[0])
        for model in (Employee, PaymentAccount, ReviewEvent, ApplicantAttachment):
            self.assertFalse(model.objects.exists())
        self.assertEqual(self.object_store.delete_object.call_count, 4)

    def test_cleanup_skips_recent_referenced_and_unmanaged_objects(self):
        self.assertRedirects(self.submit(required_documents()), reverse("thanks"))
        existing = ApplicantAttachment.objects.first().object_key
        orphan, recent = (f"{ATTACHMENTS_PREFIX}{uuid4()}/{uuid4()}" for _ in range(2))
        old = timezone.now() - timedelta(days=2)
        paginator = self.object_store.get_paginator.return_value
        paginator.paginate.return_value = [{"Contents": [
            {"Key": existing, "LastModified": old}, {"Key": orphan, "LastModified": old},
            {"Key": recent, "LastModified": timezone.now()}, {"Key": "unmanaged", "LastModified": old},
        ]}]
        with StringIO() as output:
            call_command("cleanup_attachment_uploads", stdout=output)
            self.assertIn("simulación: 1", output.getvalue())
        self.object_store.delete_object.assert_not_called()
        call_command("cleanup_attachment_uploads", "--apply", stdout=StringIO())
        self.assertEqual(self.object_store.delete_object.call_args.kwargs["Key"], orphan)


class ConcurrentRegistrationTests(RegistrationUploadsMixin, TransactionTestCase):
    def test_postgresql_conflict_is_returned_for_the_matching_field(self):
        fixtures.RegistrationFlowTests.setUpTestData.__func__(type(self))
        save = views.save_registration
        barrier = Barrier(2, timeout=10)

        def synchronized_save(*args):
            barrier.wait()
            return save(*args)

        def submit(document, phone):
            try:
                data = fixtures.RegistrationFlowTests.payload(self)
                data.update({"emp-document_number": document, "emp-phone": phone})
                return Client().post(reverse("register_temporary"), {**data, **required_documents()}, HTTP_ACCEPT="application/json")
            finally:
                close_old_connections()

        with patch("onboarding.views.save_registration", side_effect=synchronized_save):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(submit, "12345678", "999888777")
                second = pool.submit(submit, "23456789", "977665544")
                accepted, rejected = sorted((first.result(timeout=15), second.result(timeout=15)), key=lambda item: item.status_code)
        self.assertEqual(accepted.json(), {"redirect_url": reverse("thanks")})
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual([error["target"] for error in rejected.json()["errors"]], ["id_emp-email"])
        self.assertEqual(Employee.objects.count(), 1)
        self.assertEqual(ApplicantAttachment.objects.count(), 4)
        self.assertEqual(self.object_store.delete_object.call_count, 4)


class ClamStreamTests(SimpleTestCase):
    def test_scanner_protocol_and_verdicts(self):
        with patch("onboarding.attachment_storage.socket.create_connection") as connect:
            connection = connect.return_value.__enter__.return_value
            payload = ValidatedAttachment("cv", uploaded_pdf("cv.pdf"), "application/pdf")
            for reply, error in ((b"stream: OK\n", None), (b"stream: Test FOUND\n", MalwareDetected),
                                 (b"stream: error ERROR\n", AttachmentServiceUnavailable)):
                connection.reset_mock()
                connection.makefile.return_value.__enter__.return_value = BytesIO(reply)
                if error:
                    with self.assertRaises(error):
                        scan_attachment(payload)
                else:
                    scan_attachment(payload)
                sent = [call.args[0] for call in connection.sendall.call_args_list]
                self.assertEqual(sent[0], b"nINSTREAM\n")
                self.assertEqual(int.from_bytes(sent[1]), len(pdf_content()))
                self.assertEqual(sent[2], pdf_content())
                self.assertEqual(sent[3], b"\x00" * 4)
                self.assertEqual(payload.file.tell(), 0)
