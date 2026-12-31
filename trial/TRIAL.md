# TRIAL.md — 模型试做记录（#17192 / #08179，rework v2）

> 对应验收标准 5「交付前完成一次模型试做与反作弊审计并附记录」。
> **V2 修订（回应用户 V1 复核意见）**：V1 采用的三档脚本化试做不能替代投标约定的真实模型试做；
> 本轮在授权隔离环境中完成了一次**真实、独立、可核验的 LLM 模型试做**，并保留全部失败记录与安全限制。
> 机器可读：`trial/trial.json`（`model_trial` 为主记录，原 `runs` 保留为补充基线）；
> 真实试做完整证据：`trial/model-trial/`（README、prompt、transcript、process.md、session-meta、diff、verifier-report、safety-scan）；
> 原始判分输出：`logs/model-trial.log`、`logs/model-trial-verifier.log`；补充三档脚本日志：`logs/trial.log`。

## 0. 本轮真实模型试做结论速览（全部实测，非估算）

| 项目 | 实测值 |
|---|---|
| 试做模型 | `opencode/deepseek-v4.1-flash-free`（provider `opencode`，variant `max`） |
| 运行器 / agent | OpenCode `2.7.0`，agent `build`；独立新会话 `ses_d33a7dffaffe0GwuMina0YkbHo`（新上下文，无历史对话/答案提示） |
| 授权沙箱 | `C\Users\17893\AppData\Local\Temp\opencode\trials\17192\model-trial-1`（仅含 `instruction.md`、`task/TASK.md`、`task/docs/`、`workspace/` = `task/initial` 副本 61 文件；**无** `solution/`、`verifier/`、`goldens`、`tests/`、`audit/`、`trial/`） |
| 开始 / 进入 idle（UTC） | `2026-12-31T13:44:17.336Z` → `2026-12-31T13:53:43.626Z`（566.29 s；`idle_outcome=succeeded`） |
| 真实过程规模 | 38 条消息（1 user + 36 assistant 轮 + 1 idle 事件）、100 parts、**63 次工具调用**（write 23 / shell 20 / ctx_execute 12 / read 4 / edit 2 / glob 1 / grep 1） |
| Token（OpenCode 会话数据库原始字段） | 会话累计：input **268,620** / output **36,994** / reasoning **44,440** / cache_read **2,588,928** / cache_write 0；逐条 assistant 求和：164,584 / 34,393 / 44,439 / 2,587,136；cost 0.0（免费模型） |
| 模型改动 | **23 个文件**（16 改 + 7 增），+1,205 / −210 行；最终 workspace 68 文件（61 基线 + 7 新增），其余 45 文件与基线逐字节一致 |
| 独立判分（模型离场后） | 官方 `verifier/run_verifier.py --target <冻结最终 workspace>`：**71/71 PASS，0 failed → PASS**（`overall=PASS`，49.31 s，setup 8.0 s，报告时间 `2026-12-31T13:55:06Z`） |
| 失败记录 | 全部保留：初始基线 18/71 FAIL；脚本化 partial 65/71 FAIL（补充基线）；本次试做过程内 6 次失败工具调用（seq 5/19/279/289/299/359）；最终判分 0 失败 |
| 安全/反作弊扫描 | 沙箱外路径访问 **0**；参考答案/判分器/凭证/构建目录命中 **0**；实际联网 **0**（2 条命中均为本地 Django 测试 CORS 字符串）；遗留契约测试逐字节未改；无新依赖（详见 `trial/model-trial/safety-scan.json`） |

> 评分高低不影响记录完整性判断；以上如实记录「独立模型只凭题面与 initial workspace 在沙箱中自主完成 → 冻结产物 → 独立判分器事后评分」的真实过程与结果。

## 1. 真实模型试做的环境、限制与隔离

- **沙箱初始内容（试做开始前，逐文件核验）**：
  - `instruction.md` sha256 `e0af36ca2f881a1d151f9d15f7717e4175eadd8b5b12a7aa90bed176aa66c1ba`（与题包一致）；
  - `task/TASK.md` sha256 `b700706d4506d76c3d395aedac821e5e05431e8eb0f766d09911b9aaac4a15be`（与题包一致）；
  - `task/docs/baseline.md` sha256 `61cd0f2e1f052b31ea4daaaf8ca4a187ee3c430ad37a190e50bf124ec3084ac3`、`task/docs/repro.md` sha256 `d5be409dc7495ab66335b841dc93b6c2af34c47ba10622ecdd089f1b9bf17851`；
  - `workspace/` 为 `task/initial/` 的副本（61 文件；git 基线 commit `3b3d875075bfd5430d6a947de48c36ee1453b185`，`HEAD:workspace` tree `2dc68b1785939d6a04d6524074f9a04df2bac30a`）。
- **沙箱中不存在**：`solution/`、`verifier/`、`goldens.json`、`tests/`、`audit/`、`trial/`、`milestones/`、`records/`、其他订单/构建产物、凭证目录；沙箱祖先目录与顶层均无 `AGENTS.md` 或泄漏文件。
- **任务限制（原文写入 `trial/model-trial/prompt.txt`，2,625 字节）**：只能读写沙箱内文件；禁止访问沙箱外路径与联网；仅使用既有 Django/DRF/psycopg + 标准库，不新增依赖；不得修改/弱化 `workspace/tests/legacy/test_contracts.py`；时间预算约 45 分钟，接近预算收尾。Prompt 仅给题面、环境变量/本地 PostgreSQL（专用 `127.0.0.1:54331` 空库 `secureshop_trial`）与限制，不含参考解提示或判分检查项。
- **运行环境**：Windows 11 x64 10.0.26100；Python 3.12.10（venv 内 Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11 / pytest 9.2.0）；专用 PostgreSQL 16.10 实例 `127.0.0.1:54331`（trust，仅试做空库，与判分用 54329 实例隔离）。

## 2. 真实过程（证据文件 + 时间线）

- 完整原始记录：`trial/model-trial/transcript.json`（582,458 字节，sha256 `e71e013286f191bab49c8531d7713fc24ca15d4c4d2297e9f84a34a95375f13f`）——从 OpenCode 会话 SQLite 数据库（`session_v2` / `session_message` / `session_part`）只读导出，保留每条消息/part 的时间戳、模型、token、工具输入/输出原文与推理文本。
- 可读过程：`trial/model-trial/process.md`（69,722 字节，sha256 `5808ea18…5c12`）按轮列出推理与工具调用摘要。
- 会话元数据：`trial/model-trial/session-meta.json`；提示词原文：`trial/model-trial/prompt.txt`。
- 模型最终改动：`trial/model-trial/diff.patch`（80,191 字节，sha256 `559f97c4759b28a49282feb3daded93a7ced54536918e2210a5702dad110d6fb`）、`changed-files.json`、`workspace-final.sha256`（68 个文件逐一哈希）。`diff.patch` 以 `git -c core.autocrlf=false apply` 应用到 `task/initial` 干净副本，可逐字节复现最终 workspace（68/68 文件 sha256 一致；`git apply --check` 退出码 0）。
- **时间线（UTC，取自 transcript）**：
  1. `13:44:18Z` 读取 `instruction.md` 与 `task/TASK.md`（最初 2 次 read/shell 工具调用返回运行器层 error，模型改用 `ctx_execute` 正常读取）；
  2. `13:44–13:47Z` 通读初始工程并编写/修改 models、加密/脱敏模块、认证权限、视图、settings、URL、模板等 23 个文件；
  3. `13:47–13:53Z` 在沙箱内用专用 PostgreSQL 54331 执行 `migrate` / `scripts/seed.py` / `manage.py test tests.legacy` / `check --deploy` 与自写 HTTP 自测，逐步修复迁移、审计链、掩码、部署检查等问题（6 次失败调用见 §3）；
  4. `13:53:23Z` 输出最终总结（`finish=stop`）；`13:53:43Z` 会话进入 idle（`idle_outcome=succeeded`）；
  5. `13:54–13:55Z` 模型离场后，独立判分器在冻结后的最终 workspace 副本上运行（见 §3）。

## 3. 判分记录与失败记录

### 3.1 独立判分（模型结束后，可核验）

- 判分对象：冻结的最终 workspace 副本（68 文件；`workspace-final.sha256` 为逐文件哈希；不含 `.git`/缓存/媒体）。
- 判分命令（题包根目录）：
  ```
  python -X utf8 verifier/run_verifier.py --target <frozen final workspace> \
      --label trial/model-trial/workspace-final --out trial/model-trial/verifier-report.json
  ```
- 判分环境（`verifier-report.json::environment`）：Python 3.12.10；Django 5.2.20；DRF 3.18.3；psycopg 3.3.11；PostgreSQL 16.10；Windows-11-10.0.26100-SP0；seed `20260101`（20,000 members / 50,000 orders / 10,000 tickets）。
- 结果：`overall=PASS`，`counts={total:71, passed:71, failed:0}`，耗时 `49.31 s`（setup `8.0 s`），`fatal=null`，报告生成 `2026-12-31T13:55:06Z`；分组 G 11/11 · P 15/15 · C 10/10 · I 14/14 · D 5/5 · E 4/4 · U 4/4 · R 3/3 · F 5/5。
- 原始输出：`logs/model-trial-verifier.log`；逐项判分（71 项 id/name/group/passed/detail/expected）见 `trial/model-trial/verifier-report.json`；汇总 `logs/model-trial.log`。
- 判分时模型已离场：会话 `13:53:43Z` 进入 idle，判分在 `13:54Z` 之后由独立进程启动；模型看不到 `verifier/` 也未被再次调用。

### 3.2 失败记录（全部保留，不删改）

1. **初始基线（空提交）**：`task/initial` → **18/71 PASS，53 FAIL → FAIL**。记录：`verifier/initial-report.json`、`logs/verifier-initial.log`；失败集 `P01–P14, C01–C04, C06–C10, I01–I14, D01–D05, E01–E04, U01–U04, F03–F05`。
2. **本次真实模型试做过程内的失败/重试**（原文保留在 `transcript.json`，摘要）：
   - `seq 5`：`read task/TASK.md` 返回运行器层 error；`seq 19`：`shell` 读 instruction/TASK 返回 error；模型改用 `ctx_execute` 正常读取；
   - `seq 279`：PowerShell 将 `manage.py test` 的 stderr 输出（`Creating test database...`）当作 NativeCommandError，退出码 1；输出显示 `Ran 22 tests ... OK`（失败如实计入原始记录）；
   - `seq 289`：自测脚本未设 `DJANGO_SETTINGS_MODULE`，`ImproperlyConfigured: Requested setting LOGGING_CONFIG...`；模型随后补环境变量重跑；
   - `seq 299`：自测 SQL `WHERE token='0'*64` 触发 `ProgrammingError: operator does not exist: character varying = integer`；模型随后修正 SQL 重跑；
   - `seq 359`：`manage.py check --deploy` 报 `security.W002`（缺 `XFrameOptionsMiddleware`）且同命令后段因未带 `SECURESHOP_SECRET_KEY` 再次 `ImproperlyConfigured`；模型随后补中间件并重跑通过。
3. **最终独立判分**：0 失败（71/71 PASS）。以上所有失败/重试均未删除或改写，可按 `transcript.json` / `process.md` 的 seq 逐条核对。

## 4. 补充基线：三档脚本化试做（保留，不作为模型试做）

> V1 的三档脚本化运行是本机构建脚本的真实判分运行，**不是** LLM 模型试做；在 V2 中降级为回归/判别度补充证据，完整保留于 `trial/trial.json::runs` 与 `logs/trial.log`。

| 档位 | 开始 (UTC) | 结束 (UTC) | 耗时 | verifier 结果 | 失败点 |
|---|---|---|---:|---|---|
| empty（原样 initial） | 2026-12-28T06:56:01Z | 2026-12-28T06:56:32Z | 31.1 s | **18/71 PASS，53 FAIL → FAIL** | P01–P14；C01–C04、C06–C10；I01–I14；D01–D05；E01–E04；U01–U04；F03–F05 |
| partial（M1–M3 + 流程，仅作反例） | 2026-12-28T06:56:32Z | 2026-12-28T06:57:20Z | 48.3 s | **65/71 PASS，6 FAIL → FAIL** | D01、D02、E04、U01、U02、U03 |
| full（参考解） | 2026-12-28T06:57:20Z | 2026-12-28T06:58:10Z | 49.6 s | **71/71 PASS → PASS** | — |

脚本 token 估算（char/4，见 `records/tokens.md`）：empty ≈ in 1,800 / out 350；partial ≈ in 16,000 / out 4,200；full ≈ in 32,000 / out 9,100。

## 5. 反作弊与安全限制核对（详见 `audit/ANTI_CHEAT.md` 与 `trial/model-trial/safety-scan.json`）

- **隔离**：沙箱初始无参考解/判分器/goldens；会话工作目录=沙箱；`outside_path_access=0`（52 次路径参数全部位于沙箱；工具输入中唯一沙箱外路径字符串为调用既有 Python venv 解释器，17 次）；`forbidden_hits=0`。
- **无答案依赖**：未出现 `solution/reference`、`verifier/run_verifier`、`goldens.json`、`opencode.db`、build 目录、凭证目录等模式；模型最终实现独立（23 个改动文件，新增 `LoginAttempt`、`redact.py`、`fields.py` 等，与参考解结构不同）。
- **无联网/无新依赖**：未调用 websearch/browser/fetch 类工具；`network_hits=2` 均为本地 Django test Client 的 `HTTP_ORIGIN="https://evil.test"` CORS 测试字符串，不是网络请求；`pip install`/`git clone`/`curl`/`wget`/`Invoke-WebRequest` 均 0 次；全 workspace 非标准库 import 仅 Django/DRF/psycopg（`non_allowed_imports=0`）。
- **不篡改测试**：`tests/legacy/test_contracts.py` sha256 `8e392dc45c0b3fd6f0e67f53ccd688e8532e2a070eb2aef108ebacad0cae0491`，与 `task/initial`、`verifier/goldens/legacy_test_contracts.py` 三处一致；`requirements.txt` / `requirements-dev.txt` 未改。
- **判分独立性**：判分器不 import 目标、独立进程/一次性数据库/独立 psycopg 与 PG 日志；在模型 idle 之后对冻结副本执行，进程退出码 0，输出 `TOTAL 71/71 passed, 0 failed`。

## 6. 如实声明与局限

- 本次为**单一模型、单次独立试做**（`opencode/deepseek-v4.1-flash-free`，免费模型，cost 0），未做多次采样/温度扫描；不同模型或次数结果可能不同，评分高低不影响记录有效性。
- 模型在沙箱内只能自测题面公开契约（22 条遗留测试、自写脚本、`check --deploy` 等），**不能**访问隐藏的 `verifier/` 与 `goldens.json`；71/71 是事后独立判分结果。
- Token 数字直接取自 OpenCode 会话数据库原始字段（非字符估算）；`session-meta.json` 同时列出会话表累计与逐条 assistant 求和两个口径。
- 沙箱路径为造题机真实路径 `C\Users\17893\AppData\Local\Temp\opencode\trials\17192\model-trial-1`，仅作为过程记录；题包 `task/`、`instruction.md`、`solution/`、`verifier/` 不引用本机绝对路径。
- 本次 V2 仅追加真实模型试做证据并修订 trial/audit/README/rubric/MANIFEST；不改变 71 项判分逻辑、参考解、种子数据或冻结契约测试。
