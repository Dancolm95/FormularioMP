from functools import lru_cache
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from pypdf import PdfWriter


@lru_cache(maxsize=1)
def pdf_content():
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(buffer)
    return buffer.getvalue()


def uploaded_pdf(name):
    return SimpleUploadedFile(name, pdf_content(), content_type="application/pdf")


def required_documents(document_type="DNI", *, temporary=False):
    files = {"attachments-identity": uploaded_pdf("identidad.pdf"), "attachments-cv": uploaded_pdf("cv.pdf")}
    if document_type in ("DNI", "Carnet de Extranjería"):
        files["attachments-identity_reverse"] = uploaded_pdf("reverso.pdf")
    if not temporary:
        files["attachments-cul"] = uploaded_pdf("cul.pdf")
    return files


class RegistrationUploadsMixin:
    def setUp(self):
        super().setUp()
        self.scan_attachment = self.enterContext(patch("onboarding.views.scan_attachment"))
        factory = self.enterContext(patch("onboarding.attachment_storage.boto3.client"))
        self.object_store = factory.return_value

    def post_registration(self, data, route="register"):
        files = required_documents(data.get("emp-document_type"), temporary=route == "register_temporary")
        return self.client.post(reverse(route), {**data, **files})
