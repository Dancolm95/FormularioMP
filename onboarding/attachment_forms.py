import warnings
from dataclasses import dataclass

from django import forms
from django.core.files.uploadedfile import UploadedFile
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .models import ApplicantAttachment


MIB = 1024 * 1024
MAX_FILE_SIZE = 5 * MIB
MAX_ATTACHMENTS_SIZE = 50 * MIB
MAX_CHILDREN = 10
TWO_SIDED_DOCUMENTS = {"DNI", "Carnet de Extranjería"}
IDENTITY_ACCEPT = ".pdf,.jpg,.jpeg,.png"
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png"}
Category = ApplicantAttachment.Category


@dataclass(frozen=True)
class ValidatedAttachment:
    category: str
    file: UploadedFile
    content_type: str


def read_content_type(upload, *, allow_images, allow_pdf=True):
    try:
        upload.seek(0)
        if allow_pdf and upload.read(5) == b"%PDF-":
            upload.seek(0)
            pdf = PdfReader(upload, strict=True)
            if not pdf.is_encrypted and len(pdf.pages):
                return "application/pdf"
        elif allow_images:
            upload.seek(0)
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(upload, formats=list(IMAGE_TYPES)) as image:
                    content_type = IMAGE_TYPES[image.format]
                    image.verify()
                upload.seek(0)
                with Image.open(upload, formats=list(IMAGE_TYPES)) as image:
                    image.load()
                return content_type
    except (PdfReadError, OSError, ValueError, KeyError, IndexError, TypeError, EOFError, RecursionError,
            SyntaxError, OverflowError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        pass
    finally:
        upload.seek(0)
    if not allow_pdf:
        raise forms.ValidationError("Seleccione una foto válida en formato JPG o PNG.")
    accepted = "PDF, JPEG o PNG" if allow_images else "PDF"
    raise forms.ValidationError(f"Seleccione un archivo {accepted} válido y legible.")


class AttachmentInput(forms.FileInput):
    allow_multiple_selected = True


class ChildrenDocumentsField(forms.FileField):
    widget = AttachmentInput

    def clean(self, data, initial=None):
        uploads = data or []
        if len(uploads) > MAX_CHILDREN:
            raise forms.ValidationError(f"Adjunte como máximo {MAX_CHILDREN} archivos, uno por hijo/a.")
        clean_file = super().clean
        return [clean_file(upload, initial) for upload in uploads]


class ApplicantAttachmentsForm(forms.Form):
    identity = forms.FileField(label="Documento de identidad", max_length=255,
                               widget=forms.FileInput(attrs={"accept": IDENTITY_ACCEPT, "aria-describedby": "identity-help"}))
    identity_reverse = forms.FileField(label="Reverso del documento de identidad", max_length=255,
                                       widget=forms.FileInput(attrs={"accept": IDENTITY_ACCEPT, "aria-describedby": "identity-reverse-help"}))
    cv = forms.FileField(label=Category.CV.label, max_length=255, widget=forms.FileInput(attrs={"accept": ".pdf"}))
    cul = forms.FileField(label=f"{Category.CUL.label} (opcional)", required=False, max_length=255,
                          widget=forms.FileInput(attrs={"accept": ".pdf"}))
    photo = forms.FileField(label=Category.PHOTO.label, max_length=255,
                            help_text="JPG o PNG, hasta 5 MiB.",
                            widget=forms.FileInput(attrs={"accept": ".jpg,.jpeg,.png"}),
                            error_messages={"required": "Adjunte la foto del colaborador."})
    spouse = forms.FileField(label=Category.SPOUSE.label, required=False, max_length=255,
                             widget=forms.FileInput(attrs={"accept": IDENTITY_ACCEPT}))
    children = ChildrenDocumentsField(label="DNI de hijos", required=False, max_length=255,
                                      help_text="Seleccione juntos los archivos que desea adjuntar, uno por hijo/a. Máximo 10.",
                                      widget=AttachmentInput(attrs={"accept": IDENTITY_ACCEPT}))

    def __init__(self, *args, document_type, is_temporary, **kwargs):
        super().__init__(*args, **kwargs)
        self.needs_reverse = document_type in TWO_SIDED_DOCUMENTS
        self.fields[Category.IDENTITY_REVERSE].required = self.needs_reverse
        if self.needs_reverse:
            self.fields[Category.IDENTITY].label = "Frente del documento de identidad"
        if is_temporary:
            del self.fields[Category.SPOUSE]
            del self.fields[Category.CHILDREN]
        self.attachments = []

    def clean(self):
        cleaned = super().clean()
        if sum(upload.size for _, uploads in self.files.lists() for upload in uploads) > MAX_ATTACHMENTS_SIZE:
            raise forms.ValidationError("El conjunto de adjuntos supera los 50 MiB.")

        for name in self.fields:
            submitted = self.files.getlist(self.add_prefix(name))
            if name != Category.CHILDREN and len(submitted) > 1:
                self.add_error(name, "Adjunte un solo archivo en este campo.")
                continue
            if name == Category.IDENTITY_REVERSE and not self.needs_reverse:
                continue
            upload = cleaned.get(name)
            if not upload:
                continue
            uploads = upload if name == Category.CHILDREN else [upload]
            for file in uploads:
                try:
                    if file.size > MAX_FILE_SIZE:
                        raise forms.ValidationError("Cada archivo debe pesar como máximo 5 MiB.")
                    content_type = read_content_type(
                        file, allow_images=name not in (Category.CV, Category.CUL), allow_pdf=name != Category.PHOTO,
                    )
                except forms.ValidationError as error:
                    self.add_error(name, error)
                else:
                    self.attachments.append(ValidatedAttachment(name, file, content_type))
        return cleaned
