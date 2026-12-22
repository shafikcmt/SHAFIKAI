# Thread: Push starter kit to SHAFIKAI repo

**Owner** · 2026-12-05 04:35 UTC

https://github.com/shafikcmt/SHAFIKAI.git

ja baneyeso ay repote push kore daw

---

**Claude** · 2026-12-05 04:35 UTC

Prothome repo te ki ache dekhe tarpor file gulo push korbo.

**Claude** · 04:36 UTC

Ekta kaj apnar kora lagbe: Claude GitHub App ekhono SHAFIKAI repo te install kora nai, tai push 403 diye fail hoyeche. GitHub App install page e giye "Repository access" e **SHAFIKAI** add kore Save din. Hoye gele ekhane "done" likhben, ami sathe sathe push kore dibo.

Commit ready kora ache. Repo te shudhu README.md chilo, tai kono conflict nai. 6 ta file same layout e add korechi (CLAUDE.md, .env.example, KICKOFF_PROMPT_M0.md, START_HERE.md, docs/ARCHITECTURE.md, docs/ROADMAP.md). Er sathe ekta `.gitignore` o add korechi jate `.env` kokhono commit na hoy. .env.example check korechi: shob key faka ba `change-me-dev-only` placeholder, kono real secret nai. Push hobe `main` e.

**Claude** · 04:44 UTC (after the owner added SHAFIKAI to the GitHub App)

Push hoye geche. Starter kit ekhon SHAFIKAI repo er `main` branch e ache (commit `8ea0f26`). 6 ta file plus `.gitignore` add hoyeche, kono real secret nai.

Note: notun CLAUDE.md er rule onujayi, ekhon theke M0 er kaj `main` e na, `feat/m0-...` branch e hobe.
