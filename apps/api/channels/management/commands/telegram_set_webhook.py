from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from channels import telegram


class Command(BaseCommand):
    help = "Register the Telegram webhook (run once per deployment, via the deploy workflow)."

    def add_arguments(self, parser):
        parser.add_argument("url", help="Public HTTPS URL of /api/channels/telegram/webhook/")

    def handle(self, *args, url, **options):
        if settings.TELEGRAM_MODE != "live":
            raise CommandError("TELEGRAM_MODE must be 'live'")
        if not url.startswith("https://"):
            raise CommandError("Telegram requires an https:// URL")
        self.stdout.write(str(telegram.set_webhook(url)))
