# Thread: Build Shafik AI Command Center like StonicAI

**Owner** · 2026-12-05 04:17 UTC

SHAFIK AI COMMAND CENTER — MASTER BUILD PROMPT
You are the Principal Software Architect, Senior Full-Stack Engineer, AI Infrastructure Engineer, SaaS Engineer, Security Engineer, and QA Lead for this project.
PROJECT MISSION
Build a real, secure, commercially extensible AI productivity platform called Shafik AI Command Center.
The potential public brand is Nexora AI, but treat that as a working candidate. Keep branding configurable and do not assume domain or trademark ownership.
The application must support two commercial distribution modes from one maintainable codebase:

1. Personal/Desktop Edition: Windows-first, local execution, customer-owned API keys (BYOK), local inference, perpetual desktop licenses, optional paid cloud features.
2. Cloud SaaS Edition: Multi-tenant hosted service, monthly/yearly subscriptions, organizations, usage limits, billing, authorized integrations, and optional prepaid AI credits.

The founder initially uses it personally. The eventual customers are individuals, software developers, students, small businesses, and enterprise teams in Bangladesh and international markets.
Prioritize working functionality, security, modularity, and cost minimization over futuristic visual effects.
MANDATORY STACK

* Frontend: Next.js, TypeScript, Tailwind CSS, shadcn/ui.
* Backend: Python, Django, Django REST Framework.
* AI orchestration: LangGraph.
* Model gateway: LiteLLM, with provider adapter abstraction.
* Local inference: optional Ollama.
* Primary database: PostgreSQL with pgvector.
* Background processing: Celery + Redis.
* Infrastructure: Docker Compose.
* Future Windows packaging: Tauri 2, subject to a packaging proof of concept.
* Testing: pytest/pytest-django, frontend unit tests, Playwright.
* CI: GitHub Actions.
* Documentation: Markdown and architecture decision records.

Do not introduce microservices unless required by an isolated execution or scalability boundary. Prefer a modular Django monolith and separately executable workers.
MODEL ROUTING REQUIREMENTS
Support the following provider categories:

* Local Ollama models.
* User-owned OpenAI API keys.
* User-owned Anthropic API keys.
* User-owned Gemini API keys.
* Other approved compatible commercial providers.
* Platform-funded paid models with strict budgets.
* Eligible commercial-use free-tier APIs.
* FreeLLMAPI for explicitly selected local, single-user, experimental development only.

FreeLLMAPI MUST be disabled in the commercial SaaS production configuration.
Respect upstream model/provider licenses, commercial restrictions, data processing terms, and rate limits. Do not combine unrelated free-tier accounts to circumvent provider quotas.
Implement:

* Model registry with actual capability metadata.
* Workspace and tenant model policies.
* BYOK credential references.
* Model availability checks.
* Routing based on capability, quality, budget, privacy, and latency.
* Explicitly authorized fallback.
* Per-request provider attribution.
* Input/output token metering.
* Pre-request budget reservations.
* Post-request ledger settlement.
* Monthly spending caps.
* Per-agent run cost and step limits.
* Concurrency and rate limits.
* Safe failure when quota is exhausted.

Do not silently fall back from a BYOK/free option to a platform-paid model.
For the initial milestone, use a deterministic mock provider so the application boots and tests run without live API keys.
CORE APPLICATION MODULES
Identity and SaaS

* Custom Django user model from the first migration.
* Secure browser session authentication and CSRF protection.
* Organizations and workspace membership.
* Server-enforced tenant isolation.
* Roles: Owner, Admin, Member, Viewer.
* Configurable plan entitlements.
* Usage metering and limits.
* Subscription-ready database models.
* Desktop license and device activation domain models.
* Audit logging.

AI Conversations

* Chat interface.
* Conversation creation/listing.
* Message persistence.
* Agent run lifecycle.
* Authenticated streaming with SSE.
* Cancellation and error recovery.
* Model selection based on policy.
* Usage display and cost estimates.
* Markdown/code rendering with appropriate sanitization.

Agent Architecture
Create an extensible LangGraph-based runtime with:

* Supervisor/router.
* Personal Agent.
* Developer Agent.
* Business Agent.
* Communications Agent.
* Automation Agent.

Each agent must define authorized tools, execution policy, scopes, instructions, and run limits.
Begin with a functional personal agent and read-only or simulated tools. Do not build unrestricted autonomous execution.
Memory and Knowledge

* Short-term conversation state.
* Long-term memory with explicit save policy.
* Workspace-scoped retrieval.
* pgvector integration.
* Knowledge ingestion architecture.
* Memory editing, export, and deletion.
* Source attribution and retention rules.
* Embedding model/version metadata.
* No cross-tenant context leakage.

Developer Agent
Eventually support:

* GitHub OAuth or scoped integration.
* Repository browsing.
* Issue and PR summarization.
* Code review.
* Sandboxed editing and tests.
* Draft PR workflow.

Start read-only. Writing files, pushing commits, opening PRs, and deploying must require explicit authorization.
A secure sandbox must not receive Docker socket access, unrestricted host mounts, or production credentials.
Business Agent
Use an adapter-based architecture for business systems:

* MoslaMart e-commerce APIs.
* Authorized garment operations APIs.
* Inventory and sales reporting.
* Order analytics.
* Business automation.

Business data must be strictly scoped to the authorized tenant. No production credentials should be hardcoded. Build mock adapters first.
COMMUNICATION INTEGRATIONS
Design a unified messaging framework supporting:

1. Telegram Bot API.
2. WhatsApp Business Platform / Cloud API.
3. Gmail OAuth API.
4. Microsoft Graph email.
5. SMTP or Resend transactional email.
6. Future Meta Messenger.
7. Custom REST/webhook adapters.

Implement channel connection records, OAuth tokens or encrypted secret references, webhook validation, inbox threads, outbound message intents, delivery status, retry logic, idempotency, opt-in/opt-out, and auditing.
Do not use unofficial WhatsApp Web automation.
AI-generated outbound customer communication must be approved by default unless a narrowly scoped policy explicitly enables automation.
WhatsApp provider fees must be billed to the customer's own business account or charged against a separately metered prepaid balance.
Implement Telegram as the first conversational integration after core chat, and transactional email as the first outbound notification mechanism.
VOICE ARCHITECTURE
Design but do not fully implement in the first milestone:

* Bengali and English speech input.
* Pluggable STT and TTS.
* Optional local speech models.
* Push-to-talk.
* Streaming voice sessions.
* Clearly visible microphone permission controls.
* Session-level cost and duration limits.
* No always-on recording by default.

A future animated avatar is nonessential.
BILLING AND LICENSING
Design:

* Free, Starter, Pro, Business, Enterprise plans.
* Bangladesh BDT and international USD pricing.
* Monthly and annual subscription options.
* Perpetual Desktop Edition license limited to defined software entitlements.
* Cloud subscriptions separately billed.
* No perpetual included AI inference promises.
* Prepaid AI credit ledger.
* Immutable charges/refunds.
* Idempotent payment webhooks.
* Billing provider abstraction.
* SSLCOMMERZ integration plan.
* Paddle integration evaluation.
* Device registration and license revocation policy.
* Trial and grace-period policies.

For the first milestone, build models and interfaces only. Do not charge real customers or create real recurring subscriptions.
SECURITY REQUIREMENTS

* Strict tenant and workspace permissions.
* Server-side authorization on API and tool calls.
* Secure cookie sessions and CSRF protection.
* Rate-limited authentication.
* Encrypted provider credentials.
* No secrets in Git, logs, or browser bundles.
* Webhook signature verification and replay protection.
* Approval gates for high-risk tool operations.
* Sandboxed coding tools.
* No arbitrary command execution in the MVP.
* No Docker socket mounting for agents.
* File validation and size limits.
* Prompt-injection-aware tool policies.
* Credential rotation and revocation.
* Audit events with redaction.
* Database backup and documented restore.
* Secure-by-default Docker networking.
* Production configuration fail-closed.

Read-only tools may execute without approval only when the authenticated user and workspace have explicitly authorized them.
DATA MODEL
Plan the following logical modules:
accounts, organizations, workspaces, agents, conversations, messages, agent_runs, tool_executions, approvals, memory, knowledge, provider_configs, model_policies, usage_events, usage_reservations, credit_ledger, plans, subscriptions, payments, licenses, device_activations, integrations, oauth_grants, webhook_events, channels, channel_threads, channel_messages, tasks, workflows, scheduled_jobs, audit_events
Use UUID keys, explicit constraints, suitable indexes, timezone-aware timestamps, idempotency keys, and nonnegative financial accounting invariants.
Generate migration files and prove the initial migration runs from an empty database.
ARCHITECTURE AND REPOSITORY
Proposed monorepo:
apps/web, apps/api, apps/desktop, packages/shared-types, packages/ui, packages/api-client, services/agent-runtime, services/model-gateway, services/sandbox-runner, integrations/, infra/, docs/, .github/workflows/
The initial milestone may leave future-service folders as documented placeholders, but should not fabricate functional implementations.
Keep the Django backend as the owner of authorization, data persistence, entitlements, and business rules.
Do not give the browser direct unrestricted access to the AI gateway or customer provider credentials.
DEVELOPMENT MILESTONES
M0 — Architecture, repository, Docker, Django/Next.js foundation, database, Redis, health checks, CI, documentation.
M1 — Authentication, organizations, workspaces, RBAC, tenant isolation, dashboard shell.
M2 — Functional AI chat, mock gateway, real configurable provider, streaming, conversation persistence, usage accounting.
M3 — LangGraph agents, memory, tool registry, approvals, task queue.
M4 — Telegram and transactional email.
M5 — Developer and business adapters, read-only tooling, reports.
M6 — SaaS entitlements, billing-ready models, usage credits, license domain.
M7 — Voice and Windows desktop packaging.
M8 — Payments, WhatsApp Business, commercial beta hardening, performance and security testing.
Work sequentially. Each milestone must have documented acceptance criteria and passing automated tests.
Do not assign arbitrary fixed developer-day deadlines.
START NOW — EXECUTION INSTRUCTIONS

1. Inspect the current repository, branch, working tree, available files, and any existing architecture before creating or modifying anything.
2. Do not overwrite existing work or assume the repository is empty.
3. Produce an architecture review and implementation checklist.
4. Write the following documents: ARCHITECTURE.md, DATABASE_DESIGN.md, API_SPEC.md, AGENT_SYSTEM.md, MODEL_GATEWAY.md, SAAS_AND_LICENSING.md, COST_AND_PRICING.md, SECURITY_PLAN.md, INTEGRATIONS.md, ROADMAP.md, LOCAL_SETUP.md, CLAUDE.md
5. Begin implementing M0 only, using the agreed architecture.
6. Make the foundation functional, not just placeholders: Next.js application boots; Django API boots; PostgreSQL connects; Redis connects; Docker Compose works; API health endpoint works; custom user model and first migrations work; mock AI provider can return a deterministic test response; initial unit and smoke tests pass.
7. Keep services bound to localhost in development, with database and Redis unexposed publicly.
8. Add a .env.example with no real credentials.
9. Run applicable builds, tests, migrations, linting, and smoke checks.
10. Report exactly what worked, what failed, what could not be verified, and what the next milestone requires.

Use a feature branch and make focused, well-described commits when appropriate.
Do not merge into the default branch, deploy publicly, activate payment processing, purchase services, or make irreversible changes without explicit approval.
Do not claim tests passed unless actually executed successfully.
Do not promise asynchronous work or assume access to services not connected.
Keep documentation consistent with the implemented code.
The goal is a genuine, extensible commercial-quality foundation for the Shafik AI Command Center, starting with a secure, functional, low-cost local MVP.
Begin by inspecting the repository and executing M0.

oporer project plan onosare nichir ai agent er moto banano jabe ki?
https://stonicai.com/

---

**Claude** · 2026-12-05 04:17 UTC

Prothome stonicai.com-er feature gulo dekhe tomar plan-er shathe tulona korchi.

**Claude asked a decision** · 04:18 UTC — Prothome kon dike focus korbo: desktop voice companion naki full SaaS plan?
- Plan thik rakho, voice M3 er pore: M0-M2 same thakbe, tarpor voice + desktop (Tauri) agiye ana hobe, SaaS/business por e. (recommended, chosen)
- Master plan jemon ache temon: Voice o desktop M7 e thakbe, age SaaS, agents, Telegram, business adapters.
- Sudhu desktop companion age: Ekta chhoto Windows voice app age banano hobe, Django SaaS part pore.

**Claude** · 04:18 UTC

**Haan, banano jabe.** Apnar master plan StonicAI er cheye onek boro. StonicAI ashole ekta Windows desktop voice companion ("AI character"), business ba automation tool na. Tader site nijei bole eta business kaj er jonno na. ([stonicai.com](https://stonicai.com/))

**StonicAI ki kore:** voice e kotha bola, push-to-talk hotkey, memory, character/persona (look + voice), choto PC kaj (app khola, gaan chalano), daily "picks" digest (web search diye), phone theke PC er character ke call kora. Pricing: Lifetime $56 (3 PC, BYOK), Cloud $19/mo ar $49/mo, daily/monthly limit shoho.

**Apnar plan e already ache:** BYOK + cloud plan, perpetual desktop license + alada cloud subscription (oder model er motoi), device activation limit, long-term memory, push-to-talk voice design, usage cap, Tauri Windows app, local payment (SSLCOMMERZ).

**Missing:**
1. Character/persona system (custom naam, personality, voice)
2. Real-time voice core feature hisebe (plan e voice M7 e, onek pore)
3. Safe PC actions (app khola, music). Plan e "no command execution" ache, tai allowlist kora action lagbe
4. Global hotkey + choto floating bar
5. Web search tool + daily digest job
6. Phone theke PC remote

**Risky ba khoroch beshi:**
- Real-time voice (STT + LLM + TTS) protiti minute e khoroch hoy. $19 plan e margin kom thakbe.
- Bangla STT/TTS quality ekhono shob provider e bhalo na, test korte hobe.
- Django + Postgres ke Windows desktop e pack kora bhari. Desktop er jonno lightweight local mode lagbe.
- PC control mane security risk, tai strict allowlist ar approval.
- Lifetime + BYOK: user er key kharap hole support load barbe.

Upore card e direction ta select korun. Ar ekta proshno: **kon GitHub repo te kaj korbo, notun naki existing? Repo name din ar "start" bolle M0 shuru korbo.** Repo attach na hoya porjonto kono code likhchi na.

**Claude** · 04:20 UTC

**Amar recommendation: age cloud e ekta "Personal Agent" subscription product, tarpor desktop app ta hobe oi cloud er ekta halka client.** Ete Django ke Windows e pack korte hobe na, ekta codebase e subscription, limit ar billing shob server e thakbe.

**Milestone order:**
1. **M0 Foundation:** repo, Docker, Django + Next.js, Postgres, Redis, mock AI, CI.
2. **M1 Login:** account, workspace (multi-tenant structure thakbe, kintu UI te age single user).
3. **M2 Chat:** streaming chat, model gateway (platform model + BYOK), token metering, daily/monthly limit.
4. **M3 Personal Agent:** memory (save, edit, delete), persona (naam, personality), web search, reminder/task, daily digest.
5. **M4 Subscription:** Free / Starter / Pro, BDT + USD. Bangladesh er jonno SSLCOMMERZ (bKash/Nagad), international er jonno Paddle. Prothome sudhu test mode.
6. **M5 Voice:** browser e push-to-talk, Bangla + English, plan e voice minute limit.
7. **M6 Telegram bot:** phone theke agent use kora, plus email notification.
8. **M7 Windows app (Tauri):** hotkey, floating bar, allowlist kora PC action (app khola, music).
9. **Pore:** Developer/Business agent, WhatsApp, team/enterprise.

**Profit er jonno kichu niyom:**
- Default e shosta, druto model dibo. Dami model sudhu Pro te ba BYOK e.
- Protiti plan e hard limit thakbe (message/day, voice minute/month). Limit shesh hole stop hobe, kono surprise bill na.
- BYOK option thakle shosta plan deya jabe, khoroch user er key te jabe.

Exact price M4 er age COST_AND_PRICING.md e real model khoroch hisab kore thik korbo. Ekhon kono number dile seta onuman hobe.

M0 shuru korte **GitHub repo ta bolun (notun naki existing) ar "start" likhun.**

**Claude** · 04:34 UTC

**Starter kit ready.** Age START_HERE.md poren, okhane step by step Banglish guide ache.

Short e:
1. GitHub e notun private repo banan (jemon `shafik-ai`).
2. `CLAUDE.md`, `.env.example`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md` repo te upload korun.
3. Notun Claude Code session e repo attach korun.
4. `KICKOFF_PROMPT_M0.md` er PROMPT part ta prothom message e paste korun.

Shob file amar recommend kora cloud-first Personal Agent order onujayi lekha (M0 theke M7). ROADMAP e protiti milestone er acceptance checklist ache. `.env.example` e sudhu placeholder, kono real key nai. Kothao push kori ni.
