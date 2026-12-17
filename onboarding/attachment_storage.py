import logging
import socket
import struct
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

from .models import ApplicantAttachment


logger = logging.getLogger(__name__)
ATTACHMENTS_PREFIX = "applicant-attachments/"
S3_ERRORS = (BotoCoreError, ClientError)


def s3_error_code(error):
    if isinstance(error, ClientError):
        return error.response.get("Error", {}).get("Code")
    return None


class AttachmentServiceUnavailable(Exception):
    def __init__(self, message, *, service):
        super().__init__(message)
        self.service = service


class MalwareDetected(Exception):
    def __init__(self, category):
        self.category = category
        super().__init__(category)


def scan_attachment(attachment):
    try:
        endpoint = (settings.ATTACHMENTS_CLAMD_HOST, settings.ATTACHMENTS_CLAMD_PORT)
        with socket.create_connection(endpoint, timeout=5) as connection:
            connection.sendall(b"nINSTREAM\n")
            for chunk in attachment.file.chunks(chunk_size=64 * 1024):
                connection.sendall(struct.pack("!I", len(chunk)))
                connection.sendall(chunk)
            connection.sendall(b"\x00" * 4)
            with connection.makefile("rb") as response:
                result = response.readline(4096).rstrip(b"\r\n")
    except OSError as error:
        raise AttachmentServiceUnavailable("ClamAV no respondió", service="clamav") from error
    finally:
        attachment.file.seek(0)
    if result == b"stream: OK":
        return
    if result.startswith(b"stream: ") and result.endswith(b" FOUND"):
        raise MalwareDetected(attachment.category)
    raise AttachmentServiceUnavailable("ClamAV no pudo completar el análisis", service="clamav")


class AttachmentStore:
    def __init__(self):
        self.bucket = settings.ATTACHMENTS_BUCKET
        endpoint = settings.ATTACHMENTS_S3_ENDPOINT
        access_key = settings.ATTACHMENTS_ACCESS_KEY_ID
        secret_key = settings.ATTACHMENTS_SECRET_ACCESS_KEY
        if not self.bucket or bool(access_key) != bool(secret_key) or (endpoint and not access_key):
            raise AttachmentServiceUnavailable("La configuración de S3 está incompleta", service="s3")
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint or None,
            region_name=settings.ATTACHMENTS_S3_REGION,
            aws_access_key_id=access_key or None,
            aws_secret_access_key=secret_key or None,
            config=Config(
                connect_timeout=3,
                read_timeout=5,
                retries={"total_max_attempts": 2, "mode": "standard"},
                s3={"addressing_style": "path" if endpoint else "auto"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def upload(self, employee, attachments):
        pending = []
        try:
            for attachment in attachments:
                pk = uuid4()
                key = f"{ATTACHMENTS_PREFIX}{employee.pk}/{pk}"
                pending.append(ApplicantAttachment(
                    pk=pk, employee=employee, category=attachment.category, object_key=key,
                    original_name=attachment.file.name, content_type=attachment.content_type,
                    size=attachment.file.size,
                ))
                self.client.put_object(
                    Bucket=self.bucket, Key=key, Body=attachment.file,
                    ContentType=attachment.content_type, ContentLength=attachment.file.size,
                )
        except S3_ERRORS as error:
            # A timed-out PUT can have been accepted by the server.
            self.discard(pending)
            raise AttachmentServiceUnavailable("No se completó la carga en S3", service="s3") from error
        return pending

    def discard(self, attachments):
        for attachment in attachments:
            try:
                self.client.delete_object(Bucket=self.bucket, Key=attachment.object_key)
            except S3_ERRORS:
                logger.warning("No se pudo retirar una carga incompleta de S3 (%s)", attachment.pk)

    def download(self, attachment):
        return self.client.get_object(Bucket=self.bucket, Key=attachment.object_key)
