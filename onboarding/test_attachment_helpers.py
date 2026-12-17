from functools import lru_cache
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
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


def uploaded_photo():
    buffer = BytesIO()
    Image.new("RGB", (8, 8), "white").save(buffer, "PNG")
    return SimpleUploadedFile("foto.png", buffer.getvalue(), content_type="image/png")


def required_documents(document_type="DNI"):
    files = {
        "attachments-identity": uploaded_pdf("identidad.pdf"),
        "attachments-cv": uploaded_pdf("cv.pdf"),
        "attachments-photo": uploaded_photo(),
    }
    if document_type in ("DNI", "Carnet de Extranjería"):
        files["attachments-identity_reverse"] = uploaded_pdf("reverso.pdf")
    return files


class RegistrationUploadsMixin:
    def setUp(self):
        super().setUp()
        self.scan_attachment = self.enterContext(patch("onboarding.views.scan_attachment"))
        factory = self.enterContext(patch("onboarding.attachment_storage.boto3.client"))
        self.object_store = factory.return_value

    def post_registration(self, data, route="register"):
        files = required_documents(data.get("emp-document_type"))
        return self.client.post(reverse(route), {**data, **files})
