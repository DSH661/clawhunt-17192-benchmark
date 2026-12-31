# #17192 — SecureShop 会员交易平台 · 安全加固与合规改造（Harbor 超长程基准题包）

A complete, self-contained **Harbor** benchmark task package for a hard **security hardening & compliance**
problem: take an intentionally vulnerable Django 5.2 + DRF + PostgreSQL 16 e-commerce platform and harden it
(RBAC/IDOR, credentials & sessions, SQLi/XSS/upload/CSRF/CORS/headers, PII encryption+masking, hash-chained
audit log, DSR export/erasure, refund four-eyes workflow, indexes/performance) **without breaking 22 legacy
contract tests**, until an independent black-box verifier passes **71/71** checks.

- Source order: **#17192** — `[客户代发] B4 安全加固与合规改造·电商交易·困难·#08179（平台托管 $106）`
  (awarded $99.64 / 9,964 credits; hand-in window 72 h; Harbor / Ultra-Long-Horizon format).
- Task statement: [`task/TASK.md`](task/TASK.md) · Harbor entry: [`task.toml`](task.toml), [`instruction.md`](instruction.md)
- Baseline & reproduction: [`task/docs/baseline.md`](task/docs/baseline.md), [`task/docs/repro.md`](task/docs/repro.md)
- Seed `20260101`: 20,000 members (4 staff + 19,996 customers), 19,996 addresses, 200 coupons, 50,000 orders,
  50,000 items, 300 refunds, 10,000 tickets, 13,333 notes, 2,000 attachments — **100 % synthetic, no real PII**.

## What is in the box (Harbor layout + full benchmark package)

| Part | Path | Contents |
|---|---|---|
| **Harbor entry** | `task.toml`, `instruction.md`, `environment/`, `solution/solve.sh`, `tests/test.sh` | task metadata (verifier 71 checks, timeouts, resources), agent instruction, Dockerfile (not executed locally), reference-solution entry, grading entry |
| **task 题** | `task/TASK.md`, `task/docs/{baseline,repro}.md`, `task/initial/` (61 files) | contract (permission matrix, mask goldens, audit-chain spec, DSR schema, env knobs, rules), baseline numbers, runnable vulnerable workspace: Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16, 22 legacy tests `tests/legacy/test_contracts.py`, deterministic COPY/ORM seed, stdlib `bench.py`, Docker/Make scripts (reference only) |
| **solution 参考解** | `solution/DESIGN.md`, `solution/BENCHMARKS.md`, `solution/reference/` (67 files), `solution/reference-solution.patch` | 21 files changed, 4 new migrations (`0002_*` incl. data migrations and the append-only audit trigger); patch applies cleanly to `task/initial` and reproduces `solution/reference` byte-for-byte |
| **verifier 判分** | `verifier/run_verifier.py`, `common.py`, `actors.py`, `checks_{goldens,authz,session,input,pii,privacy,audit,regression,perf}.py`, `goldens.json`, `goldens/legacy_test_contracts.py`, `variants/` (S1–S9 + ALT), `check_discrimination.py`, reports, `evidence/` | independent black-box verifier (never imports the target): copies target to temp dir, creates throw-away DB, runs `migrate`+`seed.py` as subprocesses, starts the target's own `runserver`, checks via HTTP + own psycopg connection + PostgreSQL statement log: **71 checks in 9 groups** — G 11 goldens/functional, P 15 authz/RBAC/IDOR + refund/price workflows, C 10 credentials/sessions, I 14 input/transport, D 5 PII at rest/API/log, E 4 privacy/DSR, U 4 audit chain, R 3 regression, F 5 perf/concurrency/EXPLAIN |
| **discrimination & mutation** | `verifier/discrimination-report.json`, `verifier/mutation-report.json`, `tools/mutate_tests.py` | 9 shortcut variants (S1–S9) must fail their `must_fail` list, ALT second correct implementation (raw-SQL authz, custom PBKDF2/HMAC/`alt1:` ciphertext, raw-SQL audit chain, renamed indexes) must pass 71/71; 14 single-defect code mutants (M01–M14) all killed |
| **Harbor extras** | `milestones/` (M0–M6 + Mermaid/text DAG + 7 executable checkpoints), `records/` (real timestamps, wait seconds, token estimates + trajectory template), `trial/` (real independent model trial in `trial/model-trial/` + 3-tier scripted baseline), `audit/` (anti-cheat 20 checks) | satisfies “里程碑拆解+依赖图+检查点、时间戳/等待时长/token 记录、模型试做、反作弊审计” |
| **provenance** | `README.md`, `LICENSE`, `SOURCES.md`, `THIRD-PARTY.md`, `UNIQUENESS.md`, `rubric.md/json`, `tools/{check_package,make_manifest}.py`, `logs/`, `MANIFEST.sha256`, `package-report.json` | MIT + explicit bilingual AI training/evaluation/modification grant; 100 % original & synthetic; 100-point rubric mapping the 6 Harbor criteria to evidence; raw UTF-8 logs; SHA-256 manifest |

## Results at a glance (all real runs, native PostgreSQL 16.10)

| Target | Overall | Passed / Total | Groups (G/P/C/I/D/E/U/R/F) | Elapsed |
|---|---|---:|---|---:|
| `solution/reference` | **PASS** | **71 / 71** | 11/11 · 15/15 · 10/10 · 14/14 · 5/5 · 4/4 · 4/4 · 3/3 · 5/5 | 51.3 s (setup 7.4 s) |
| `task/initial` (empty submission) | **FAIL** | **18 / 71** (53 failed) | 11/11 · 1/15 · 1/10 · 0/14 · 0/5 · 0/4 · 0/4 · 3/3 · 3/5 | 30.7 s (setup 6.4 s) |
| ALT (2nd correct implementation) | **PASS** | **71 / 71** | all 9 groups | ~1 min |
| S1–S9 (shortcut variants) | **FAIL** | each hits every id in its `must_fail` | 9/9 variants rejected (`overall_ok=true`, 10/10 incl. ALT) | see report |
| M01–M14 (single-defect mutants) | **killed** | 14/14 killed, 0 alive | expected checks fail for each mutant | see report |
| Real independent model trial (rework v2) | **PASS** | **71 / 71** | 11/11 · 15/15 · 10/10 · 14/14 · 5/5 · 4/4 · 4/4 · 3/3 · 5/5 | 49.3 s (model session 566.3 s, 63 tool calls, 23 files changed) |

- Initial failures are exactly: `P01–P14, C01–C04, C06–C10, I01–I14, D01–D05, E01–E04, U01–U04, F03–F05` (53 checks);
  initial passes functional goldens `G01–G11`, `P15`, legacy `R01–R03`, `C05`, `F01–F02`.
- Key measurements (`verifier/report.json` F-group details): `GET /api/me` P95 **70.1 ms** (budget 400 ms, initial 67.7 ms);
  SQL/request **2** for `/api/me` and **5** for `/api/orders/<id>` (budgets 5 / 8); token lookup **Index Scan**
  (initial `Seq Scan`); heavy-member order page **Incremental Sort → Index Scan using ix_order_member_created**
  (initial `Sort → Bitmap Heap Scan`); concurrency 8×10 → own reads **200**, `X-Admin` spoof **403**, cross-order reads **404** (initial: 200 / **200** / **200**).

### Rework v2 — real independent model trial (primary AC5 evidence)

In an authorized isolated sandbox (only `instruction.md`, `task/TASK.md`, `task/docs/`, and a copy of `task/initial`; no solution/verifier/goldens),
a fresh OpenCode session (`opencode/deepseek-v4.1-flash-free`, variant `max`, agent `build`, session `ses_d33a7dffaffe0GwuMina0YkbHo`)
worked autonomously for 566.29 s (2026-12-31T13:44:17Z → 13:53:43Z), 38 messages / 100 parts / 63 tool calls,
using 268,620 input / 36,994 output tokens (OpenCode session DB; cost 0.0), changing 23 files (16 modified + 7 added, +1205/−210 lines).
After the model went idle, the independent verifier graded the frozen final workspace: **71/71 PASS, 0 failed** (49.31 s) —
full transcript, diff, report and safety scan are in `trial/model-trial/`; 6 in-trial failed calls, the 18/71 initial failure and the scripted
partial 65/71 failure are all retained (not deleted). The v1 scripted 3-tier runs remain as a clearly-labelled supplementary baseline.

## Quick verification

```powershell
$py = "python"        # Python 3.12 with Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11 / pytest 9.2.0
cd <package root>     # directory that contains task.toml and verifier/

& $py -X utf8 tools\check_package.py --no-write                           # 5/5 parts present + manifest ok
& $py -X utf8 verifier\run_verifier.py --target solution\reference --no-out   # 71/71 PASS
& $py -X utf8 verifier\run_verifier.py --target task\initial --no-out         # 18/71 PASS, 53 failed -> FAIL
& $py -X utf8 verifier\check_discrimination.py                            # 10 variants, overall_ok=True
& $py -X utf8 tools\mutate_tests.py                                       # 14 mutants, killed=14 alive=0
& $py -X utf8 milestones\checkpoints\checkpoint_m6.py                     # full 71/71 via checkpoint helper
```

(Hold the shared `pg.lock` directory while running verifier/discrimination/mutation so that PostgreSQL statement-log
auditing in F02 is not polluted by other local processes. Everything was executed natively on PostgreSQL 16.10;
Docker/make/bash/Harbor runner were **not** executed on the authoring host and the docs say so explicitly.)

## Documents

- Task contract: [`task/TASK.md`](task/TASK.md) · Baseline: [`task/docs/baseline.md`](task/docs/baseline.md) · Repro: [`task/docs/repro.md`](task/docs/repro.md)
- Reference design: [`solution/DESIGN.md`](solution/DESIGN.md) · Benchmarks: [`solution/BENCHMARKS.md`](solution/BENCHMARKS.md)
- Milestones/DAG/checkpoints: [`milestones/milestones.md`](milestones/milestones.md), [`milestones/dag.md`](milestones/dag.md), [`milestones/checkpoints/README.md`](milestones/checkpoints/README.md)
- Records: [`records/timestamps.md`](records/timestamps.md), [`records/tokens.md`](records/tokens.md), [`records/trajectory_template.json`](records/trajectory_template.json)
- Trial & anti-cheat: [`trial/TRIAL.md`](trial/TRIAL.md) (real independent model trial, rework v2), [`trial/model-trial/README.md`](trial/model-trial/README.md) (prompt, transcript, process, diff, verifier report, safety scan), [`audit/ANTI_CHEAT.md`](audit/ANTI_CHEAT.md) (20 checks)
- Rubric: [`rubric.md`](rubric.md), [`rubric.json`](rubric.json) · License: [`LICENSE`](LICENSE) · Sources: [`SOURCES.md`](SOURCES.md), [`THIRD-PARTY.md`](THIRD-PARTY.md), [`UNIQUENESS.md`](UNIQUENESS.md)
