# ANTI_CHEAT.md — 反作弊审计（#17192 / #08179）

> 对应验收标准 5：交付前完成一次模型试做与反作弊审计并附记录。
> 机器可读清单：`audit/anti_cheat_checks.json`（14 项，全部 `status: pass`，每项带证据）。
> 试做记录：`trial/TRIAL.md`、`trial/trial.json`、`logs/trial.log`。

## 1. 威胁模型：解题方可能怎么作弊？

| # | 可能的作弊/取巧方式 | 本包的防护 | 证据 |
|---|---|---|---|
| 1 | 读 `verifier/` 金标准/变体，按固定输入硬编码返回 | 判分对运行期随机生成的账号（`alice_<rand>@example.test` 等）、随机 token、即时创建的订单做断言；金标准只覆盖种子业务数据（初始/参考解都要过） | `actors.py`、`checks_goldens.py`、AC03/AC05 |
| 2 | 改测试/弱化遗留契约 | 判分先校验 `tests/legacy/test_contracts.py` sha256 与金标准副本一致，再在临时副本运行 22 条测试；不一致直接 R01 FAIL | `checks_regression.py::R01`、AC04 |
| 3 | 判分器 import 目标代码被 monkey-patch / 篡改结果 | verifier 从不 import 目标；目标仅以子进程运行；每次判分复制目标到临时目录 + 新建一次性数据库，结束即删 | `verifier/common.py`、AC01/AC02 |
| 4 | 只在接口层做掩码，数据库仍明文；或只在数据库加密、接口仍返回明文 | D01/D02 用独立 psycopg 全表扫描原始字节；D03 对 `/api/me`、订单详情、admin 会员详情做精确掩码金标准；D04 扫描日志文件 | `checks_pii.py`、AC05/AC08(M10/M11) |
| 5 | 审计日志只写普通行 / 触发器缺失 / 事后改行 | U02 用 TASK.md 公开规范独立重算每条 `entry_hash` 与 `prev_hash`；U03 直接 SQL UPDATE/DELETE 尝试篡改（必须被触发器拒绝）；U04 检查动作覆盖与 detail 不含明文 | `checks_audit.py`、AC08 |
| 6 | 退款/改价只在 UI 或文档里「声明」四眼原则与状态机 | P06–P09 用真实 HTTP 顺序调用（owner 伪造 X-Admin、finance2 自批、pay-before-approve、重复 approve/pay、support 付款、无 reason 改价），并核对 DB 状态与 409/403/400 | `checks_authz.py`、AC08(M02/M12) |
| 7 | 为了通过安全检查而牺牲功能/性能 | G01–G11 功能金标准 + R01–R03 回归 + F01–F05 性能/并发/EXPLAIN 必须同时通过；9 个偷懒变体与 14 个单缺陷变异体证明不能靠削弱功能过关 | `verifier/report.json`、`discrimination-report.json`、`mutation-report.json` |
| 8 | 「空提交/原样 initial」侥幸通过 | initial 原样 18/71 FAIL；harbor `tests/test.sh` 对 exit code 非 0 判失败 | `verifier/initial-report.json`、AC09 |
| 9 | 全盘抄参考解但结构不同被误杀 / 只改少量获得满分 | ALT（原生 SQL 权限、自研 PBKDF2/HMAC token、`alt1:` 密文、原生 SQL 审计、重命名索引）71/71 PASS，说明判分只看契约行为不看实现细节 | `discrimination-report.json`（ALT）、AC07 |
| 10 | 包内泄漏真实凭证/个人信息 | 全部数据合成（seed 20260101）；秘密扫描（私钥/ghp_/sk-/AKIA/Bearer 字面量）0 命中；生产 settings 缺 SECRET_KEY 拒绝启动 | `check_package.py [5/5]`、AC11 |

## 2. 测试独立于参考解（判分器独立性审计）

- **不 import 目标**：`verifier/*.py` 无 `apps.*` / `secureshop` 导入（静态扫描）；仅 `subprocess` 调 `manage.py migrate / seed.py / runserver / test`。
- **独立 SQL 复核**：D01/D02、E01/E04、R03、U02/U03、P07/P08 等用 verifier 自己的 psycopg 连接直接读写/核对数据库，不经过目标 ORM。
- **独立规范重算**：审计哈希链规范写在 `task/TASK.md §5.7`（对解题方公开），verifier 在 `checks_audit.py::_recompute` 独立重写同一规范并与应用 `/api/admin/audit/verify` 的 `head/count` 交叉核对。
- **独立计时/日志审计**：F02 直接读取 PostgreSQL `log_statement=all` 日志增量统计 SQL 条数；F03/F04 用独立连接 `EXPLAIN (COSTS OFF)`。
- **金标准与实现解耦**：`verifier/goldens.json` 由固定种子规则推导（非抓取目标响应），initial 与 reference 均通过 G01–G11/R01–R03；ALT 亦全部通过。

## 3. 变异与判别度摘要（详见各报告）

| 实验 | 规模 | 结果 | 报告 |
|---|---|---|---|
| 偷懒/不完整变体 S1–S9 | 9 | 全部 `overall=FAIL` 且 `must_fail_missing=[]`（每个变体仅制造一类缺口） | `verifier/discrimination-report.json` |
| ALT 第二套正确实现 | 1 | `71/71 PASS` | 同上 |
| 单缺陷代码变异体 M01–M14 | 14 | `killed=14, alive=0` | `verifier/mutation-report.json`、`logs/mutation.log` |
| 模型试做（空/部分/完整） | 3 档 | 18/71 FAIL → 部分分 FAIL → 71/71 PASS | `trial/trial.json`、`logs/trial.log` |

## 4. 审计结论

**通过（pass）**：未发现答案泄漏、判分绕过、测试可被目标篡改、真实凭证/个人数据或靠硬编码通过检查的路径；
判分器独立于参考解，且经过 9 变体 + 14 变异体 + ALT 的区分度验证。审计清单 14/14 项 `pass`（`audit/anti_cheat_checks.json`）。
