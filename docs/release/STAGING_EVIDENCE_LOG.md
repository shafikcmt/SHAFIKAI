# Staging evidence log

How to use: follow `docs/release/STAGING_VERIFICATION_RUNBOOK.md`. Change a row to **PASS** only with a real evidence
reference (file under `docs/release/evidence/` with *redacted* output, run URL, or ticket link). Never record
credentials. Preflight output is not evidence. Any FAIL or NOT VERIFIED row keeps the release at **NO-GO**.

**Release decision: NO-GO** (unchanged; all six conditions NOT VERIFIED).

| # | Condition | Status | Verification date (UTC) | Operator | Evidence reference | Notes / blockers |
|---|---|---|---|---|---|---|
| 1 | Real Anthropic inference (`verify_live_llm`) | NOT VERIFIED | — | — | — | Needs a dedicated low-limit Anthropic test key supplied by the operator; never run live |
| 2 | Real SMTP delivery (`send_test_email` + reset flow) | NOT VERIFIED | — | — | — | Needs SMTP credentials, a sender domain with SPF/DKIM/DMARC, and a test inbox |
| 3 | Staging TLS, proxy count, admin restriction (`check_prod_config.py`) | NOT VERIFIED | — | — | — | Needs the real staging host, certificate, proxy and admin allow-list; local rehearsal (12/12) is not evidence |
| 4 | Off-host encrypted backup | NOT VERIFIED | — | — | — | Needs a real off-host target, `BACKUP_UPLOAD_CMD`, age recipient, heartbeat monitor |
| 5 | Sentry error tracking + uptime alert | NOT VERIFIED | — | — | — | Needs `SENTRY_DSN` and repo variable `UPTIME_API_URL`; the uptime workflow only runs from the default branch after the owner-approved merge |
| 6 | Staging restore with the separately stored `FIELD_ENCRYPTION_KEY` | NOT VERIFIED | — | — | — | Depends on 4; needs the separately stored key and age identity retrieved from their own store |

## Entries
Append one block per verification attempt (including failures), newest last:

```
### <date UTC> — condition <n> — <PASS|FAIL>
Operator: <name>
Command(s): <exact commands, no secrets>
Exit code: <n>
Redacted output: <path under docs/release/evidence/ or inline>
Notes: <anything that differed from expected>
```

(no attempts recorded yet)
