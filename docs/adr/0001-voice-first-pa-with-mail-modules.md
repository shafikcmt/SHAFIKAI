# ADR 0001 — Voice-first personal assistant with mail, calendar and custom skills

- Status: Accepted (owner approved the plan and screen designs on 2026-12-10)
- Design reference: "Shafik AI personal assistant — screen designs" canvas (PA home, mail dashboard, AI draft editor, plans and billing, admin, personalization, desktop companion, mail accounts, skills and training)

## Context
The owner wants to sell AI features on monthly subscription plans. The first request was Gmail features
(inbox summary, important-mail detection, AI drafts with To/CC, send after approval, daily summary). It
grew into a full personal assistant (PA) that users talk to by voice, name themselves, and teach new skills.

## Decision
1. **The product is a PA hub, mail is a module.** The home screen is a voice-first hub: today's brief
   (mail, calendar, tasks, notes), a push-to-talk orb with live transcript, and an approval queue.
2. **Persona per user.** Each workspace sets the PA's name, personality, voice, reply language and orb
   colour (`agents` app, M3). Mails still go out under the user's own name.
3. **Every write is approved.** Sending mail, creating events/reminders, and any desktop file change go
   through the `Approval` model (ARCHITECTURE §5 tool risk levels). Voice "approve" is allowed but the
   approval card always shows From/To/CC/Subject/attachments first.
4. **Mail providers behind one interface.** `channels/mail` gets a provider interface with Gmail (G1),
   Google Workspace (same OAuth), Microsoft Graph and IMAP/SMTP (G1b). Tokens and app passwords are
   encrypted with `FIELD_ENCRYPTION_KEY`; disconnect deletes synced data.
5. **Custom skills = instructions + retrieval, not fine-tuning.** Skills are stored steps + trigger
   phrases + allowed tools; knowledge is workspace-scoped pgvector retrieval; "teach by example" stores
   sample replies (M3b).
6. **Web first, desktop later.** A browser cannot read local folders, so commands like "explain the file
   in Desktop\demo and mail it" ship with the Tauri desktop companion (M7) using user-chosen folders.
7. **Payments.** SSLCOMMERZ (bKash, Nagad, cards in BDT) + Paddle (USD, merchant of record), as already in
   ARCHITECTURE §4. Stripe is not used because it does not onboard Bangladesh-registered businesses.
8. **AI cost is the platform's.** Plan limits (messages, voice minutes, mailboxes, drafts, skills,
   documents) are set from measured cost per user in M4; admin sees AI cost per user.

## Consequences
- Milestone order: M0 → M1 → M2 → M3 → M3b → G1 → G1b → G2 → M4 → M5 (voice) → M6 → M7 (see ROADMAP).
- **Google verification is on the critical path for selling G1.** `gmail.readonly` is a restricted scope:
  public launch needs OAuth app verification and an annual CASA security assessment by a Google-approved
  assessor (several weeks, paid). Until then the app runs in Google "Testing" mode with a capped list of
  test users. `gmail.send` is a sensitive scope (verification only). Microsoft 365 tenants may require
  admin consent and publisher verification.
- Mail content is never shown in the admin panel and never sent to logs.
