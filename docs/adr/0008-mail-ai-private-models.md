# 0008 — Mail AI: private models only, drafts sent by the user

Status: Accepted (2026-12-10)

## Context
G1b adds an AI inbox summary, an important-mail flag and AI reply drafts. Mail is the most
private data the product holds. The Free plan's live model is the Gemini free tier, whose
terms allow Google to use prompts to improve its products. We must not send customer mail there,
and CLAUDE.md rule 7 forbids silently moving a user to a platform-paid model instead.

## Decision
1. `AIModel.private_data_ok` (admin-editable, default false). Only models marked true may read
   mail. The offline mock model is marked true; the Gemini free-tier model stays false.
2. Mail AI uses the workspace's normal model (`default_model`). If that model is not
   `private_data_ok`, the call is refused with `private_model_required` before anything is
   reserved or sent. No other model is tried. The Mail page explains why.
3. Mail text is untrusted. It is wrapped in `<mail>` data blocks (our closing tag is neutralised
   inside bodies), the system prompt says to treat it as data, and mail calls offer the model
   no tools, so text in a mail cannot trigger an action.
4. The AI only writes drafts (`MailDraft`). A draft is sent only when its owner presses Send and
   then confirms the recipients. The send endpoint locks the draft row, so a double click sends
   once; a failed send returns the draft to editable. The audit log records who sent from which
   mailbox and how many recipients, never the content or addresses.
5. Replies go from the mailbox the mail came to, in the same Gmail thread (`threadId`,
   `In-Reply-To`, `References`). Subject newlines are removed, so no header can be injected.
6. Important mail is flagged by simple rules (starred, Gmail "important", a keyword in the
   subject in English or Bangla). It costs nothing, and the reason is shown next to the mail.
7. Limits: `Plan.monthly_mail_summaries` and `Plan.monthly_ai_drafts` count successful calls with
   purpose `mail_summary` / `mail_draft` this month (platform key and BYOK alike, because they are
   features, not tokens). Tokens still count against the normal token limits.

## Consequences
- On the Free plan with live AI on, mail AI is off until the owner adds a private model (for
  example a paid Gemini, Claude Haiku or a local Ollama model) and makes it the plan default,
  or a workspace adds its own key for a model marked private.
- "Learn my style from sent mail" and AI drafts of new mails from chat come later in G1.
