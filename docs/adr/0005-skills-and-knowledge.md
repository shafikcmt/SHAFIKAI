# ADR 0005: Custom skills and knowledge base

- Status: Accepted (M3b)
- Date: 2026-12-10

## Decision
1. **A skill is data, not code:** name, trigger phrases, plain-language steps, allowed tools and
   an optional daily hour. No user code runs. A trigger phrase in a chat message (case-insensitive,
   longest match wins) adds the steps to the system prompt and limits the offered tools to the
   skill's list. The runtime also refuses any tool outside that list.
2. **Same risk policy.** Read tools run; write tools create an Approval, also for scheduled runs.
   A **test run** uses a dry-run mode: read tools run, every other tool only reports what it would
   ask. Test runs still reserve budget and record usage (`purpose=skill_test`).
3. **Scheduled skills** run once a day after their local hour (Celery beat), as the user who made
   them, into a new chat. A user who left the workspace or is now a viewer is skipped.
4. **Knowledge base** keeps only extracted text chunks (local hashing embedder, pgvector HNSW),
   never the uploaded file. Files are checked by extension and magic bytes, size-capped, and
   Office files are checked for zip bombs before parsing. The `search_knowledge` read tool
   searches the current workspace only.
5. **Teach by example**: per-user sample replies; the two closest are added to the prompt.
   Learning from sent mail needs Gmail and moves to G1.
6. **Plan limits**: `Plan.max_skills` and `Plan.max_documents`, checked under a workspace row
   lock so two requests cannot both pass the limit. M4 entitlements will replace these fields.

## New dependencies
`pypdf`, `python-docx`, `openpyxl`: pure-Python readers for PDF, Word and Excel. No system
packages and no network calls.
