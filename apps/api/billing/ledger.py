from django.db import transaction

from .models import CreditAccount, CreditLedgerEntry


class InsufficientCredits(Exception):
    pass


@transaction.atomic
def apply(workspace, delta: int, reason: str, idempotency_key: str, user=None) -> CreditLedgerEntry:
    """Append a ledger entry and update the balance atomically. Idempotent per key."""
    CreditAccount.objects.get_or_create(workspace=workspace)
    account = CreditAccount.objects.select_for_update().get(workspace=workspace)
    # Checked under the account lock so concurrent duplicates cannot both apply.
    existing = CreditLedgerEntry.objects.filter(idempotency_key=idempotency_key).first()
    if existing:
        return existing
    new_balance = account.balance + delta
    if new_balance < 0:
        raise InsufficientCredits(f"Balance {account.balance} cannot cover {-delta}")
    account.balance = new_balance
    account.save(update_fields=["balance", "updated_at"])
    return CreditLedgerEntry.objects.create(
        workspace=workspace,
        delta=delta,
        balance_after=new_balance,
        reason=reason,
        idempotency_key=idempotency_key,
        created_by=user,
    )


def balance(workspace) -> int:
    acct = CreditAccount.objects.filter(workspace=workspace).first()
    return acct.balance if acct else 0
