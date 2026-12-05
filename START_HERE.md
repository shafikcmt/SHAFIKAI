# Shafik AI — Start Here (Banglish guide)

Ei folder e apnar notun Claude Code session shuru korar shob file ache.

## File list
| File | Repo te kothay rakhben | Kaj |
|---|---|---|
| `KICKOFF_PROMPT_M0.md` | rakhte hobe na | Session er prothom message e paste korben |
| `CLAUDE.md` | repo root | Claude er standing rules |
| `docs/ARCHITECTURE.md` | `docs/` | System design |
| `docs/ROADMAP.md` | `docs/` | Milestone + acceptance criteria |
| `.env.example` | repo root | Env variable template (kono real secret nai) |

## Step by step

1. **GitHub e notun private repo banan.** Naam example: `shafik-ai`. README add korun jate `main` branch thake.
2. **File gulo repo te din.** GitHub website e "Add file > Upload files" diye upore table onujayi `CLAUDE.md`, `.env.example`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md` upload korun. Commit message: `docs: add starter architecture and roadmap`.
3. **Claude Code session kholen** (claude.ai/code ba Claude project). Repo ta session e add/attach korun. GitHub connect na thakle age connect korun.
4. **`KICKOFF_PROMPT_M0.md` er "PROMPT" part ta copy kore prothom message e paste korun.**
5. Claude age repo inspect korbe, plan dibe, tarpor `feat/m0-foundation` branch e kaj korbe. Shesh e report dibe: ki pass korlo, ki fail, ki verify kora jay ni.
6. **Apni review korben.** Thik thakle PR open korte bolben. Merge apni nije approve korben.
7. M0 merge hole porer session e bolben: "ROADMAP.md onujayi M1 start koro." Protiti milestone alada branch + PR.

## Golden rules
- Real API key, password kokhono repo te na. Sudhu local `.env` e (git ignore kora).
- Production deploy, real payment, merge — shob apnar explicit "ok" chara na.
- Ek session e ek milestone. Context boro hoye gele notun session.
- Deploy pore GitHub Actions diye hobe, manual server command na.
