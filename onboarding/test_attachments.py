from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch
from uuid import uuid4

from botocore.exceptions import ClientError, ReadTimeoutError
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import OperationalError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from . import tests as fixtures
from .attachment_forms import MIB, ValidatedAttachment
from .attachment_storage import ATTACHMENTS_PREFIX, AttachmentServiceUnavailable, MalwareDetected, scan_attachment
from .models import ApplicantAttachment, CatalogOption, Employee, PaymentAccount, ReviewEvent
from .test_attachment_helpers import RegistrationUploadsMixin, pdf_content, required_documents, uploaded_pdf


class ApplicantAttachmentTests(RegistrationUploadsMixin, TestCase):
    setUpTestData = classmethod(fixtures.RegistrationFlowTests.setUpTestData.__func__)
    payload = fixtures.RegistrationFlowTests.payload

    def submit(self, files, *, route="register", **data):
        return self.client.post(reverse(route), {**self.payload(), **data, **files})

    def test_planilla_files_are_linked_and_staff_download_is_private(self):
        files = required_documents()
        files["attachments-children"] = [uploaded_pdf("hijo-1.pdf"), uploaded_pdf("hijo-2.pdf")]
        files["attachments-spouse"] = uploaded_pdf("conyuge.pdf")
        self.assertRedirects(self.submit(files), reverse("thanks"))
        person = Employee.objects.get()
        self.assertCountEqual(person.attachments.values_list("category", flat=True),
                              ["identity", "identity_reverse", "cv", "cul", "children", "children", "spouse"])
        cv = person.attachments.get(category="cv")
        self.assertEqual(cv.content_type, "application/pdf")
        self.assertEqual(cv.size, len(pdf_content()))
        self.assertNotIn(cv.original_name, cv.object_key)
        self.assertEqual(self.scan_attachment.call_count, 7)
        self.assertEqual(self.object_store.put_object.call_count, 7)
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

    def test_temporal_requires_both_dni_sides_and_cv_but_cul_is_optional(self):
        files = required_documents(temporary=True)
        files.pop("attachments-identity_reverse")
        files.pop("attachments-cv")
        response = self.submit(files, route="register_temporary")
        self.assertEqual(set(response.context["attachment_form"].errors), {"identity_reverse", "cv"})
        self.assertFalse(Employee.objects.exists())
        self.object_store.put_object.assert_not_called()
        response = self.submit(required_documents(temporary=True), route="register_temporary")
        self.assertRedirects(response, reverse("thanks"))
        self.assertCountEqual(ApplicantAttachment.objects.values_list("category", flat=True),
                              ["identity", "identity_reverse", "cv"])

    def test_planilla_requires_cul_and_caps_children(self):
        files = required_documents()
        files.pop("attachments-cul")
        files["attachments-children"] = [uploaded_pdf(f"{index}.pdf") for index in range(11)]
        response = self.submit(files)
        self.assertEqual(set(response.context["attachment_form"].errors), {"cul", "children"})
        self.object_store.put_object.assert_not_called()

    def test_passport_accepts_one_image_using_its_real_content_type(self):
        CatalogOption.objects.create(category="document_type", label="Pasaporte")
        image = BytesIO()
        Image.new("RGB", (5, 5), "white").save(image, "PNG")
        files = required_documents("Pasaporte", temporary=True)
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
        self.scan_attachment.side_effect = AttachmentServiceUnavailable()
        self.assertContains(self.submit(required_documents()), "Vuelva a seleccionar", status_code=503)
        self.object_store.put_object.assert_not_called()
        self.assertFalse(Employee.objects.exists())

    def test_partial_upload_is_cleaned_and_the_request_can_be_retried(self):
        self.object_store.put_object.side_effect = [{}, ReadTimeoutError(endpoint_url="http://storage:8333")]
        self.assertEqual(self.submit(required_documents()).status_code, 503)
        attempted = [call.kwargs["Key"] for call in self.object_store.put_object.call_args_list]
        self.assertEqual([call.kwargs["Key"] for call in self.object_store.delete_object.call_args_list], attempted)
        self.assertFalse(Employee.objects.exists())
        self.assertFalse(ApplicantAttachment.objects.exists())
        self.object_store.put_object.side_effect = None
        self.assertRedirects(self.submit(required_documents()), reverse("thanks"))

    def test_database_error_rolls_back_and_removes_uploaded_objects(self):
        with patch("onboarding.views.ReviewEvent.objects.create", side_effect=OperationalError("fallo de prueba")):
            self.assertEqual(self.submit(required_documents()).status_code, 503)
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
