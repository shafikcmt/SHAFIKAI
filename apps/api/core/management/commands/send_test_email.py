import smtplib
import time

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Operator tool: send ONE test email through the configured backend and report the outcome."
    )

    def add_arguments(self, parser):
        parser.add_argument("to")

    def handle(self, *args, **opts):
        backend = settings.EMAIL_BACKEND.rsplit(".", 2)[-2]
        self.stdout.write(
            f"backend={backend} host={settings.EMAIL_HOST or '-'} port={settings.EMAIL_PORT}"
        )
        if backend == "console":
            raise CommandError("EMAIL_BACKEND is the console backend: nothing would be delivered.")
        t0 = time.perf_counter()
        try:
            n = send_mail(
                f"{settings.APP_BRAND_NAME} SMTP check",
                "If you can read this, SMTP delivery works.",
                None,
                [opts["to"]],
                fail_silently=False,
            )
        except smtplib.SMTPAuthenticationError as exc:
            raise CommandError(
                f"SMTP authentication failed ({exc.smtp_code}): check EMAIL_HOST_USER/PASSWORD"
            ) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise CommandError(f"SMTP send failed: {type(exc).__name__}: {exc}") from exc
        self.stdout.write(
            f"accepted_by_server={n} latency_ms={(time.perf_counter() - t0) * 1000:.0f}"
        )
        self.stdout.write("SMTP CHECK: PASS (confirm the message arrived in the inbox, not spam)")
