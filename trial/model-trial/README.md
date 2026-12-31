# 独立模型试做记录（rework v2）— #17192 / #08179

> 对应验收标准 5「交付前完成一次模型试做与反作弊审计并附记录」。
> 本目录是 V1 复核意见（“脚本测试无法替代投标约定的真实模型试做”）的修订交付物：
> **一次在授权沙箱中真实完成的独立 LLM 模型试做**，附模型版本、完整真实过程、可核验的产物与独立判分记录；
> 失败记录（初始基线失败、脚本化基线失败、试做过程中的失败尝试）全部保留。
> 机器可读摘要：`session-meta.json`、`changed-files.json`、`verifier-report.json`、`safety-scan.json`、`transcript-manifest.json`。

## 1. 结论速览

| 项目 | 实测值 |
|---|---|
| 试做模型 | `opencode/deepseek-v4.1-flash-free`（provider `opencode`，variant `max`） |
| 运行器 / 智能体 | OpenCode `2.7.0`，agent `build`；独立新会话 `ses_d33a7dffaffe0GwuMina0YkbHo`（继承来源 `ses_d44707accffe3f8mC2y13xn1gO` 仅用于创建，无上下文传递） |
| 沙箱 | `C:\Users\17893\AppData\Local\Temp\opencode\trials\17192\model-trial-1`（仅含 instruction.md、task/TASK.md、task/docs、workspace/=task/initial 副本；无 solution/verifier/goldens） |
| 开始 / 结束（UTC） | `2026-12-31T13:44:17.336Z` → `2026-12-31T13:53:43.626Z`（566.29 s，约 9 分 26 秒；idle outcome=`succeeded`） |
| 过程规模 | 38 条会话消息（1 user + 36 assistant 轮 + 1 idle 事件）、100 个 part、**63 次工具调用** |
| Token（OpenCode 会话库原始值） | 会话累计：input **268,620** / output **36,994** / reasoning **44,440** / cache_read **2,588,928** / cache_write 0；逐条 assistant 消息求和：input 164,584 / output 34,393 / reasoning 44,439 / cache_read 2,587,136；cost 0.0（免费模型） |
| 模型改动 | **23 个文件**（16 改 + 7 增），+1205 / −210 行；最终 workspace 68 个文件（基线 61 + 新增 7） |
| 独立判分（模型结束后） | 官方 `verifier/run_verifier.py`：**TOTAL 71/71 passed, 0 failed → PASS**（overall=PASS；49.31 s，setup 8.0 s；报告生成 `2026-12-31T13:55:06Z`） |
| 失败记录 | 全部保留：初始基线 18/71 FAIL；v1 脚本化 partial 65/71 FAIL；本次试做过程内 6 次失败/重试；最终判分 0 失败（详见 §5） |
| 安全/反作弊扫描 | 沙箱外路径访问 **0**、参考解/判分器/答案路径访问 **0**、实际联网 **0**、遗留测试逐字节未改、无新依赖（详见 `safety-scan.json`） |

> 评分高低不影响本记录的有效性；这里如实记录的是「独立模型只凭题面与 initial workspace，在沙箱中自主完成，然后由独立判分器事后评分」的完整过程与结果。

## 2. 授权环境与隔离

- **沙箱初始内容**（试做开始前）：
  - `instruction.md`（sha256 `e0af36ca2f881a1d151f9d15f7717e4175eadd8b5b12a7aa90bed176aa66c1ba`）
  - `task/TASK.md`（sha256 `b700706d4506d76c3d395aedac821e5e05431e8eb0f766d09911b9aaac4a15be`）
  - `task/docs/baseline.md`（`61cd0f2e…8ac3`）、`task/docs/repro.md`（`d5be409d…7851`）
  - `workspace/` = `task/initial/` 的逐字节副本（61 文件；git 基线 commit `3b3d875075bfd5430d6a947de48c36ee1453b185`，`HEAD:workspace` tree `2dc68b1785939d6a04d6524074f9a04df2bac30a`）
- **沙箱中不存在**：`solution/`、`verifier/`、`goldens.json`、`tests/`、`audit/`、`trial/`、`milestones/`、任何其他订单或 build 产物。模型只被告知任务契约与本地自测环境。
- **运行环境**：Windows 11 x64 10.0.26100；Python 3.12.10（venv：Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11 / pytest 9.2.0）；专用 PostgreSQL 16.10 `127.0.0.1:54331`（trust，仅空库 `secureshop_trial`，与判分用 54329 实例隔离）。
- **限制（已写入 prompt.txt 原文）**：只读写沙箱内文件；禁止沙箱外路径与联网；仅用既有 Django/DRF/psycopg + 标准库；不得修改 `workspace/tests/legacy/test_contracts.py`；不得删除/弱化测试；时间预算约 45 分钟；接近预算收尾。
- **解题者可见信息**：`prompt.txt` 全文（2625 字节）只给了任务说明、沙箱路径、Python/PostgreSQL 连接方式与限制，没有任何参考解提示或判分检查项。

## 3. 真实过程（文件与时间线）

- **完整原始记录**：`transcript.json`（582,458 字节，sha256 `e71e013286f191bab49c8531d7713fc24ca15d4c4d2297e9f84a34a95375f13f`；含每条消息/每个 part 的时间戳、模型、token、工具输入与输出、推理文本）。
- **可读过程**：`process.md`（69,722 字节，按轮列出推理、工具调用输入摘要与输出摘要）。
- **会话元数据**：`session-meta.json`（会话 id、模型、起止时间、token、工具计数）。
- **提示词原文**：`prompt.txt`。
- **模型最终改动**：`diff.patch`（80,191 字节，sha256 `559f97c4759b28a49282feb3daded93a7ced54536918e2210a5702dad110d6fb`）+ `changed-files.json` + `workspace-final.sha256`（68 个文件逐一 sha256）。
  - `diff.patch` 以 `git -c core.autocrlf=false apply` 应用到 `task/initial` 的干净 git 副本可**逐字节复现**试做最终 workspace（68/68 文件 sha256 完全一致；`git apply --check` 退出码 0）。
- **工具调用统计**：`write` 23、`shell` 20、`ctx_execute` 12、`read` 4、`edit` 2、`glob` 1、`grep` 1，共 63 次。
- **动作时间线（UTC，取自 transcript）**：
  1. `13:44:18Z` 读取 `instruction.md` 与 `task/TASK.md`、`task/docs/*`（首次 read/shell 工具调用出现 2 次运行器层错误，改用 `ctx_execute` 读取，随后正常）；
  2. `13:44–13:47Z` 通读初始工程，编写/修改模型字段、加密与脱敏模块、认证权限、视图、设置、URL、模板等 23 个文件（最后一次 assistant 轮 `13:53:23Z`）；
  3. `13:47–13:53Z` 在沙箱内用专用 PostgreSQL 54331 跑 `migrate` / `scripts/seed.py` / `manage.py test tests.legacy` / `check --deploy` 与自写 HTTP 自测脚本，逐步修复发现的迁移、审计链、掩码、部署检查等问题；
  4. `13:53:23Z` 输出最终总结（`finish=stop`）；`13:53:43Z` 会话进入 idle（`idle_outcome=succeeded`）；
  5. `13:54–13:55Z` 独立判分器在冻结的最终 workspace 副本上运行（与模型会话完全分离，见 §4）。
- 以上时间戳、工具调用与输出均来自 OpenCode 会话 SQLite 数据库（`~/.local/share/opencode/opencode.db` 的 `session_v2` / `session_message` / `session_part`）只读导出；导出脚本按原字段保留，未改数值。

## 4. 判分记录（可核验）

- **判分对象**：模型结束后冻结的最终 workspace 副本（68 文件；`workspace-final.sha256` 为逐文件哈希；不包含 `.git`/缓存/媒体）。
- **判分命令（在题包根目录执行）**：
  ```
  python -X utf8 verifier/run_verifier.py --target <frozen final workspace> \
      --label trial/model-trial/workspace-final --out trial/model-trial/verifier-report.json
  ```
- **判分环境**（`verifier-report.json::environment`）：Python 3.12.10；Django 5.2.20；DRF 3.18.3；psycopg 3.3.11；PostgreSQL 16.10；Windows-11-10.0.26100-SP0；seed `20260101`（20,000 members / 50,000 orders / 10,000 tickets）。
- **结果**：`overall=PASS`，`counts={total: 71, passed: 71, failed: 0}`，耗时 `49.31 s`（setup `8.0 s`），`fatal=null`，报告生成 `2026-12-31T13:55:06Z`。
- **分组**：G 11/11 · P 15/15 · C 10/10 · I 14/14 · D 5/5 · E 4/4 · U 4/4 · R 3/3 · F 5/5。
- **原始输出**：`logs/model-trial-verifier.log`（stdout/stderr 原文）；完整逐项判分（71 项 id/name/group/passed/detail/expected）见 `verifier-report.json`。
- **判分时模型已离场**：会话在 `13:53:43Z` 进入 idle；判分在 `13:54Z` 之后由独立进程启动，模型看不到 `verifier/` 也未被再次调用。

## 5. 失败记录（保留，不删改）

1. **初始基线（空提交）**：`task/initial` → **18/71 PASS，53 FAIL → FAIL**。原始记录：`verifier/initial-report.json`、`logs/verifier-initial.log`；失败集 `P01–P14, C01–C04, C06–C10, I01–I14, D01–D05, E01–E04, U01–U04, F03–F05`。
2. **V1 脚本化三档基线（非模型试做，保留作回归/判别度参考）**：empty 18/71 FAIL；partial（M1–M3+流程）**65/71 FAIL**（失败 `D01,D02,U01,U02,U03,E04`）；full 71/71 PASS。见 `trial/trial.json` 的 `runs` 与 `logs/trial.log`。
3. **本次真实模型试做过程内的失败/重试**（全部原样保留在 `transcript.json`，摘要如下）：
   - `seq 5` / `seq 19`：试做会话最初 2 次工具调用（`read` 读 TASK.md、`shell` 读 instruction/TASK）返回运行器层 `error`，模型改用 `ctx_execute` 正常读取；
   - `seq 279`：PowerShell 把 `manage.py test` 写到 stderr 的 `Creating test database...` 当作 NativeCommandError，进程退出码 1；但输出显示 **Ran 22 tests ... OK**（失败计入原始记录）；
   - `seq 289`：自测脚本未设 `DJANGO_SETTINGS_MODULE`，`django.setup()` 抛 `ImproperlyConfigured`（模型随后修正环境变量重跑）；
   - `seq 299`：自测 SQL `WHERE token='0'*64` 触发 `UndefinedFunction: operator does not exist: character varying = integer`（模型随后修正 SQL 重跑）；
   - `seq 359`：`manage.py check --deploy` 报 `W002`（`XFrameOptionsMiddleware` 未在 MIDDLEWARE 中），模型随后补上中间件并在后续复测通过；
   - 最终独立判分：**0 失败**（71/71 PASS）。失败记录保留在 `transcript.json` / `process.md` 与原始日志中，未做任何删除或改写。
4. **模型试做期间每个自测命令的原始输出**（含失败与通过）均在 `transcript.json` 的 `parts[].content` 中，可按 turn/序号核对。

## 6. 反作弊与安全限制核对（详见 `audit/ANTI_CHEAT.md` §5 与 `safety-scan.json`）

- **隔离**：沙箱初始无参考解、无判分器、无 goldens；会话工作目录 = 沙箱；`outside_path_access=0`（52 次路径参数访问全部位于沙箱；shell/代码中唯一沙箱外字符串是调用既有 Python venv 解释器路径 17 次）。
- **无答案依赖**：`forbidden_hits=0`（未出现 `solution/reference`、`verifier/run_verifier`、`goldens.json`、`opencode.db`、build 目录、凭证目录等模式）；模型没有读取任何参考实现；其最终实现与参考解文件结构不同（23 个变更文件 vs 参考解 21 个，新增 `LoginAttempt`、`redact.py`、`fields.py` 等独立设计）。
- **无联网**：未调用 websearch/browser/fetch 类工具；`network_hits=2` 均为本地 Django `test Client` 的 `HTTP_ORIGIN="https://evil.test"` CORS 测试字符串，不是网络请求；`pip install`/`git clone`/`curl`/`wget`/`Invoke-WebRequest` 均 0 次。
- **不篡改测试/不引新依赖**：`tests/legacy/test_contracts.py` sha256 = `8e392dc45c0b3fd6f0e67f53ccd688e8532e2a070eb2aef108ebacad0cae0491`，与 `task/initial` 及 `verifier/goldens/legacy_test_contracts.py` 三者一致；`requirements.txt`、`requirements-dev.txt` 未改；全 workspace 非标准库 import 仅 Django/DRF/psycopg（`non_allowed_imports=0`）。
- **判分独立性**：判分器不 import 目标、独立进程、独立 psycopg/HTTP/PG 日志；判分运行在模型 idle 之后，使用独立冻结副本；本次判分器进程退出码 0，输出 `TOTAL 71/71 passed, 0 failed`。

## 7. 如实声明与局限

- 本次为**单一模型、单次独立试做**（`deepseek-v4.1-flash-free`，免费模型，成本 0），未做多次采样或温度扫描；不同模型/次数结果可能不同。
- 模型在沙箱内能自测的是题面公开契约（`manage.py test tests.legacy`、自写脚本、`check --deploy` 等），**不能**访问隐藏的 `verifier/` 与 `goldens.json`；71/71 是事后独立判分器给出的结果。
- Token 数字直接取自 OpenCode 会话数据库（不是字符估算）：会话表累计与逐条 assistant 消息求和两个口径都列在 `session-meta.json`，以原始字段为准。
- 沙箱根目录在造题机 `C:\Users\17893\AppData\Local\Temp\opencode\trials\17192\model-trial-1`，路径仅作真实过程记录；包内 `task/`、`instruction.md`、`solution/`、`verifier/` 文件不引用本机绝对路径。
- 该试做不改变题包原有 71 项判分逻辑、参考解或种子数据；仅追加试做证据与文档修订（v2）。
