from django.core.management.base import BaseCommand, CommandError

from ai_gateway import crypto
from ai_gateway.models import ProviderCredential


class Command(BaseCommand):
    help = (
        "Check that every stored BYOK key decrypts with the CURRENT FIELD_ENCRYPTION_KEY. "
        "Prints counts only, never key material. Exit code 1 if any fail (e.g. wrong key after a restore)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--min",
            type=int,
            default=0,
            help="fail unless at least this many keys decrypted (0 passes vacuously on an empty table)",
        )

    def handle(self, *args, **opts):
        ok = bad = 0
        for cred in ProviderCredential.objects.all().iterator():
            try:
                value = crypto.decrypt(cred.encrypted_key)
                if value[-4:] != cred.last4:
                    raise ValueError("last4 mismatch")
                ok += 1
            except Exception:
                bad += 1
        self.stdout.write(f"byok_credentials ok={ok} failed={bad}")
        if bad:
            raise CommandError(
                "some BYOK credentials cannot be decrypted with this FIELD_ENCRYPTION_KEY"
            )
        if ok < opts["min"]:
            raise CommandError(
                f"expected at least {opts['min']} decryptable BYOK credential(s), found {ok}"
            )
