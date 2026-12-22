# Handoff — continue Shafik AI from any Claude account

Written 2026-12-22, checked against `main` at `744cd69` (CI and Desktop workflows green on that commit).
Read this first if you are a new Claude session with no earlier context. If this file and the code
disagree, trust the code and fix this file.

## মালিকের জন্য: নতুন অ্যাকাউন্টে যেভাবে শুরু করবেন
1. নতুন Claude অ্যাকাউন্টে login করে [GitHub connect করুন](https://claude.ai/connect-github) (একই GitHub `shafikcmt`)।
2. নতুন project বা Claude Code session-এ `shafikcmt/SHAFIKAI` রিপো যোগ করুন। পুরনো চ্যাট পড়াতে চাইলে private history রিপোটাও যোগ করুন।
3. প্রথম message হিসেবে নিচের লেখাটা paste করুন:

```
Read CLAUDE.md, docs/HANDOFF.md and docs/ROADMAP.md in shafikcmt/SHAFIKAI, then check the open PRs
and the latest CI run. Tell me in short Bangla where the project stands and what you suggest next.
Do not write code until I answer.
```

## Reading order for Claude
1. `CLAUDE.md`: hard rules. 2. This file. 3. `docs/ROADMAP.md`: ticked and open items per milestone.
4. `docs/ARCHITECTURE.md`, `docs/DESIGN_SYSTEM.md`. 5. The ADR for the area you touch (`docs/adr/`).
6. `docs/LOCAL_SETUP.md` to run and test.

## Where the project stands
The web app and a first Windows app are built and merged. **Nothing is deployed**, no real payment has
been taken, and no live AI, mail, calendar, speech or payment provider has been exercised: tests use mocks.

| PR | What it added | Decision record |
|---|---|---|
| [#2](https://github.com/shafikcmt/SHAFIKAI/pull/2) | M0: Django API, Next.js web, Docker Compose, CI | ADR 0001 |
| [#3](https://github.com/shafikcmt/SHAFIKAI/pull/3) | M1: email accounts, workspaces, roles, audit events, dashboard | |
| [#4](https://github.com/shafikcmt/SHAFIKAI/pull/4) | M2: streaming chat, AI gateway, usage limits, own API keys (BYOK), dark design | ADR 0002 |
| [#5](https://github.com/shafikcmt/SHAFIKAI/pull/5) | M3: Personal Agent, approvals, memory, notes, reminders, daily brief | ADR 0003 |
| [#6](https://github.com/shafikcmt/SHAFIKAI/pull/6) | Free-first services: Tavily or SearXNG search, Gemini free tier | ADR 0004 |
| [#7](https://github.com/shafikcmt/SHAFIKAI/pull/7) | M3b: custom skills, knowledge base, teach by example | ADR 0005 |
| [#8](https://github.com/shafikcmt/SHAFIKAI/pull/8) | M4a: billing core, SSLCOMMERZ and Paddle sandbox | ADR 0006 |
| [#9](https://github.com/shafikcmt/SHAFIKAI/pull/9) | M4b: staff overview, cost and pricing method | `docs/COST_AND_PRICING.md` |
| [#10](https://github.com/shafikcmt/SHAFIKAI/pull/10) | G1a: connect Gmail, sync, read | ADR 0007 |
| [#11](https://github.com/shafikcmt/SHAFIKAI/pull/11) | G1b: mail summary, important mail, reply drafts | ADR 0008 |
| [#12](https://github.com/shafikcmt/SHAFIKAI/pull/12) | G1c: Outlook / Microsoft 365 | ADR 0009 |
| [#13](https://github.com/shafikcmt/SHAFIKAI/pull/13) | G1d: other mail over IMAP/SMTP | ADR 0010 |
| [#14](https://github.com/shafikcmt/SHAFIKAI/pull/14) | G2: Google Calendar | ADR 0011 |
| [#15](https://github.com/shafikcmt/SHAFIKAI/pull/15) | M5: push-to-talk, read-aloud replies | ADR 0012 |
| [#16](https://github.com/shafikcmt/SHAFIKAI/pull/16) | Persona time zone, reading voice, greeting | |
| [#17](https://github.com/shafikcmt/SHAFIKAI/pull/17) | M7: desktop sign-in with a device code | ADR 0013 |
| [#18](https://github.com/shafikcmt/SHAFIKAI/pull/18) | M7: Windows floating bar, hotkey, push-to-talk, approvals | `docs/DESKTOP.md` |

The Windows installer was compiled once on GitHub with a placeholder server address, so it cannot sign
in. The app was run on Linux, never on Windows. The build artifact expires 14 days after 2026-12-10.

## Important: a second, unmerged version exists
Draft [PR #1](https://github.com/shafikcmt/SHAFIKAI/pull/1) (`claude/blissful-goodall-7lquun`, 33 commits,
2026-12-06) is a **separate build of the same product**, made from the starter kit in another session
before the merged work began. It shares only the starter-kit commit with `main`.

- **Do not merge it.** It rewrites the same apps with different models, migrations and ADR numbers.
- It has things `main` does not have: Telegram and transactional email (M6), invite-only registration,
  account lockout and trusted-proxy handling, web security headers, stricter production checks, error
  tracking, uptime checks, encrypted backup and restore scripts, load tests, and staging runbooks.
- Use it as a reference: port one topic at a time to `main`, rewritten for `main`'s models, with tests.
  Start from `docs/security/M9-SECURITY-REVIEW.md` and `docs/release/PRIVATE_BETA_READINESS.md` there.
- The owner has not been asked yet whether to close it. Ask before closing it or deleting the branch.

`feat/m0-foundation` is also an old, unmerged first try at M0. The other `feat/*` branches are merged
(some by squash, so git may still list them as unmerged).

## Decisions the owner made
- **Product:** a personal assistant (PA) sold on monthly plans, not only a mail tool. Web first, then a
  Windows app that is a thin client of the cloud API. Voice-first dark look, original to Shafik AI.
- **Persona:** each user names their own PA and picks personality, language and voice.
- **Approvals:** nothing is sent, saved or changed until the user approves it.
- **Mail:** Gmail, Outlook and office mail over IMAP. Mail never goes to a model that may train on it.
- **Free first:** use free tiers for every service for now, each behind a setting so it can be upgraded.
- **AI cost:** the platform pays for AI and plan limits cover it. BYOK stays as an option.
- **UI:** every screen stays smart, standard and the same as the approved design.
- **Merging:** Claude opens the PR for each milestone and merges it once CI is green, without waiting.
- **Still needs the owner's explicit OK:** any deploy, real payments, anything that costs money.
- **Brand:** "Shafik AI" is a working name. The owner finds it informal and asked for a more professional
  one. Suggestions were given, none chosen. Keep the name configurable (`APP_BRAND_NAME`).

The owner writes in Bangla, Banglish and English. Reply in short, simple Bangla.

## Waiting on the owner
| Needed | For |
|---|---|
| Server and domain | First deploy, and an installer that can sign in |
| Google Cloud OAuth client ID and secret | Gmail and Calendar (up to 100 test users before Google's review) |
| Microsoft Entra app registration | Outlook |
| `GROQ_API_KEY` (free) | Real speech-to-text; Bangla is untested until then |
| `GEMINI_API_KEY` (free) and `TAVILY_API_KEY` (free) | Live chat and web search |
| A private AI model for mail (paid Gemini, Claude Haiku or local Ollama) | Mail summaries and drafts |
| Starter and Pro prices (BDT, USD) and limits | Opening paid plans; no price is set |
| SSLCOMMERZ and Paddle sandbox accounts | Testing payments |
| Code signing account | Removing the Windows "Unknown publisher" warning |

Before selling Gmail access to the public, Google requires app verification and a yearly CASA security
assessment. Keys go in the server's `.env` or GitHub Actions secrets, never in git or chat.

## What to build next
Suggested order. Only the first item was offered to the owner; confirm the order with them.
1. **Finish M7:** allowlisted local actions (open an app, media keys) and user-chosen folder access.
2. **Harden before any deploy:** port the security, backup and production checks from PR #1.
3. **M6:** Telegram and transactional email, using PR #1 as the reference.
4. **Deploy workflow:** none exists on `main`. Deploys must go through GitHub Actions.
5. **Open G1, G1b, G2 items:** new mail drafted from chat, unified inbox, learn my style from sent mail,
   Microsoft calendar, today's events in the daily brief.
6. **Later:** Developer and Business agents, WhatsApp, teams, public beta hardening.

Small clean-up: `apps/api/dump.rdb` is an empty Redis dump committed by accident; it can be deleted.

## Full history
The complete chats, the approved screen designs and the screenshots are kept in a separate private
repository, because this repository is public. The planned name is `shafikcmt/shafikai-history`. If a session
cannot open it, ask the owner to add it. This file is enough to continue without it.

Keep this file current: update it in the same PR whenever a milestone lands or the owner decides something.
