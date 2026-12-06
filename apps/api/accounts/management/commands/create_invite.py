from django.core.management.base import BaseCommand

from accounts.invites import create_invite


class Command(BaseCommand):
    help = "Create a private-beta invite for an email. The code is printed ONCE."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--days", type=int, default=7)

    def handle(self, *args, **opts):
        invite, code = create_invite(opts["email"], days=opts["days"])
        self.stdout.write(
            f"Invite for {invite.email} (expires {invite.expires_at:%Y-%m-%d %H:%M} UTC)"
        )
        self.stdout.write(f"Code: {code}")
