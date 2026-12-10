"""Errors shared by every mail provider. Messages are safe to show to the user."""


class MailProviderError(Exception):
    """The mail provider refused or failed."""


class NeedsReconnect(MailProviderError):
    """The refresh token no longer works (revoked or expired)."""
