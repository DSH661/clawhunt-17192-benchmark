# rubric.md — 验收 rubric（#17192 / 来源单号 #08179）

> 机器可读版：`rubric.json`（policy `secureshop-rubric-v1`）。判定规则：6 条来源验收标准逐条**是/否**，
> 全部「是」= 通过（任一「否」= 不通过）。总分 **100** = 验收标准 6×12（72）+ 证据与工程质量 28。

## A. 六条验收标准（72 分）

| # | 验收标准（来源订单原文） | 判定 | 得分 | 交付什么 | 怎么验证 / 证据 |
|---|---|---|---|---:|---|---|
| AC1 | 一个 Harbor 任务环境「电商交易·安全加固与合规改造」：任务说明、环境、参考解、判分测试齐全，环境可稳定复现 | **是** | 12/12 | `task.toml`、`instruction.md`、`environment/Dockerfile`、`task/TASK.md`+`docs/{baseline,repro}.md`、`task/initial/`（7 迁移、22 条遗留测试、seed）、`solution/reference/`（11 迁移）+`reference-solution.patch`、`verifier/`（71 项）、`tests/test.sh`、`solution/solve.sh` | `python tools/check_package.py --no-write` → `5/5 parts present` + `manifest: ok`；`build\17192\clean_repro.py` 在全新临时拷贝中：check_package 通过 → 对 initial 新拷贝 `git apply` 补丁 → 22 条遗留测试 OK → verifier initial 18/71 FAIL → verifier reference 71/71 PASS → `# clean-repro: OK`（`logs/clean-repro.log`）；原生 PostgreSQL 16.10 实测，Docker/Harbor 未在本机执行已如实注明 |
| AC2 | 参考解通过判分，空提交不通过 | **是** | 12/12 | `solution/reference/`、`verifier/report.json`、`verifier/initial-report.json` | `verifier/run_verifier.py --target solution/reference` → **71/71 PASS**；`--target task/initial`（空提交/原样）→ **18/71 PASS、53 FAIL → overall FAIL**；`trial/trial.json` 三档：empty 18/71 FAIL、partial（仅 M1–M3+流程）FAIL、full 71/71 PASS；原始日志 `logs/verifier-reference.log`、`logs/verifier-initial.log` |
| AC3 | 测试经变异测试验证并附结果 | **是** | 12/12 | `tools/mutate_tests.py`、`verifier/mutation-report.json`、`verifier/check_discrimination.py`、`verifier/discrimination-report.json`、`verifier/variants/`（S1–S9 + ALT） | 14 个单缺陷代码变异体 M01–M14：**killed=14, alive=0**（每个变异体命中 `expected_kill`，含 `failing_checks/passed/total/score`）；判别度 10 变体：S1–S9 全部 `overall=FAIL` 且 `must_fail_missing=[]`，ALT（原生 SQL 权限/自研密码学/原生 SQL 审计/重命名索引）**71/71 PASS**，`overall_ok=true`；日志 `logs/mutation.log`、`logs/discrimination.log` |
| AC4 | 附里程碑拆解、依赖图、各里程碑检查点 | **是** | 12/12 | `milestones/milestones.md`（M0–M6 逐里程碑：输入/输出/验证命令/通过标准）、`milestones/dag.md`（Mermaid + 文本 DAG + 子任务→判分 ID→文件对照）、`milestones/checkpoints/checkpoint_m0.py … m6.py` + `_lib.py` | 7 个检查点脚本均真实调用独立 verifier（`--only` 子集断言）：M0 基线 G/R/F01/F02 过 + P01/P04/C01/D01 败；M1 P01–P15（15/15）；M2 C01–C10（10/10）；M3 I01–I14（14/14）；M4 D01–D05+U01–U04（9/9）；M5 P07–P09+E01–E04+U04（8/8）；M6 全量 71/71；汇总 `logs/milestones.log`（7 个 `OK: all expected checks behaved as required`） |
| AC5 | 交付前完成一次模型试做与反作弊审计并附记录（含时间戳/等待时长/token） | **是** | 12/12 | `trial/TRIAL.md`+`trial/trial.json`+`logs/trial.log`；`audit/ANTI_CHEAT.md`+`audit/anti_cheat_checks.json`（14 项）；`records/timeline.json`+`timestamps.md`+`tokens.json`+`tokens.md`+`trajectory_template.json` | 三档试做（empty/partial/full）真实运行并记录时间戳、耗时、失败 ID、token 估算与失败点；反作弊 14 项逐项 `status=pass` 带证据（判分器不 import 目标、随机账号即时生成、金标准种子推导、遗留测试三处同哈希、变体/ALT/变异全覆盖、无答案泄漏、无外网/凭证）；时间戳/等待（锁定 3.3 s、TTL 2.5 s、pg.lock 串行等待）与 token 记录/模板齐备 |
| AC6 | 附来源与授权说明 | **是** | 12/12 | `SOURCES.md`、`LICENSE`、`THIRD-PARTY.md`、`UNIQUENESS.md` | SOURCES：全原创、固定种子 20260101 纯合成（20,000/50,000/10,000…）、无真实数据/PII/凭证、MIT；LICENSE：MIT + 中英文明确 AI 训练/评测/改写/再分发授权；THIRD-PARTY：随包第三方「无」，仅列 Django 5.2.20/DRF 3.18.3/psycopg 3.3.11/pytest 9.2.0/PostgreSQL 16.10 依赖许可；UNIQUENESS：与 #20190/#19484/#19259 的差异与本包独有设计；秘密扫描 0 命中 |

## B. 证据与工程质量（28 分）

| # | 项目 | 分值 | 得分 | 证据 |
|---|---|---:|---:|---|
| Q1 | 判分器独立性：不 import 目标，仅 HTTP/独立 psycopg/子进程/PG 语句日志；每次判分一次性副本+一次性数据库 | 6 | 6 | `verifier/common.py::TargetContext`、`checks_perf.py::F02`、`tools/check_package.py [4/5]`、`audit/anti_cheat_checks.json` AC01/AC02 |
| Q2 | 71 项检查广度与零容差：G11/P15/C10/I14/D5/E4/U4/R3/F5；掩码金标准/计数精确/DQ 式断言；EXPLAIN/并发/PG 日志审计 | 6 | 6 | `verifier/checks_*.py`、`verifier/goldens.json`、`verifier/report.json` |
| Q3 | 判别度与 ALT：9 个偷懒/不完整变体全部命中 must_fail；第二套结构不同的正确实现 71/71 通过 | 6 | 6 | `verifier/discrimination-report.json`、`verifier/variants/ALT-raw-sql-alt-impl/` |
| Q4 | 证据留存：`logs/` 全部原始输出（verifier-initial/reference、discrimination、mutation、milestones、legacy-tests、patch-apply、bench、trial、clean-repro、check_package）、`MANIFEST.sha256`、`package-report.json`、`check_package` 不动点 | 5 | 5 | `logs/`、`MANIFEST.sha256`、`package-report.json`、`logs/check_package.log` |
| Q5 | 如实披露：无 Docker/make/Harbor 实测（Docker 脚本仅静态校验）；token 为字符估算并说明方法；试做为自动化脚本化试做（本机无外部 LLM API） | 5 | 5 | `task/docs/repro.md`、`records/tokens.md`、`trial/TRIAL.md`、`THIRD-PARTY.md` |

**合计：72 + 28 = 100 / 100，判定：通过（pass）。**

## C. 复验命令（任何人可重跑）

```powershell
$py = "python"        # Python 3.12 + Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11
cd <package root>
& $py -X utf8 tools\check_package.py --no-write        # 5/5 parts present + manifest ok
& $py -X utf8 verifier\run_verifier.py --target solution\reference --no-out   # 71/71 PASS
& $py -X utf8 verifier\run_verifier.py --target task\initial --no-out         # 18/71 PASS, 53 failed -> FAIL
& $py -X utf8 milestones\checkpoints\checkpoint_m1.py   # 例：M1 子集 15/15
```
