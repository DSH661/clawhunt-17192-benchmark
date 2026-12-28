# BENCHMARKS.md — 实测基准与判分结果（#17192 / #08179）

> 所有数字来自原生 PostgreSQL 16.10 + Python 3.12（venv）+ Django 5.2.20 + DRF 3.18.3 + psycopg 3.3.11 的真实运行；
> 原始输出在 `logs/` 与 `verifier/*.json`。造题机无 Docker/make，Docker/Harbor 路径未在本机执行（见 `task/docs/repro.md`）。
> 判分/变异期间独占本机 PG（`pg.lock` 串行），SQL 计数来自 PostgreSQL `log_statement=all` 日志。

## 1. 总体判分（独立 verifier，71 项，9 组）

| 目标 | 结果 | 通过/总数 | 分组（G/P/C/I/D/E/U/R/F） | 耗时 |
|---|---|---:|---|---:|
| `task/initial`（空提交/原样） | **FAIL** | **18 / 71**（53 失败） | 11/11 · 1/15 · 1/10 · 0/14 · 0/5 · 0/4 · 0/4 · 3/3 · 3/5 | 30.7 s（setup 6.4 s） |
| `solution/reference`（参考解） | **PASS** | **71 / 71** | 11/11 · 15/15 · 10/10 · 14/14 · 5/5 · 4/4 · 4/4 · 3/3 · 5/5 | 51.3 s（setup 7.4 s） |

- 初始态唯一通过的非功能项：G01–G11（业务金标准）、P15（未认证 401）、R01–R03（22 条遗留契约/种子金标准/种子不变量）、C05（锁定窗口过期后登录成功，初始无限速所以也通过）、F01/F02（延迟与 SQL 预算）。
- 初始态失败 53 项覆盖：P01–P14（越权/伪造/X-Admin/退款/改价/附件）、C01–C04/C06–C10、I01–I14、D01–D05、E01–E04、U01–U04、F03–F05。
- 报告：`verifier/report.json`、`verifier/initial-report.json`；日志：`logs/verifier-reference.log`、`logs/verifier-initial.log`。

### 关键性能/审计实测（`verifier/report.json` 的 F 组 detail）

| 检查 | 预算 | initial | reference |
|---|---|---|---|
| F01 `GET /api/me` P95（25 次不同 URL） | ≤ 400 ms | 67.7 ms | **70.1 ms** |
| F02 SQL/请求（PG 日志） | me ≤5；订单详情 ≤8 | 2 / 5 | **2 / 5** |
| F03 EXPLAIN token 查找 | Index Scan，无 Seq Scan | `Seq Scan on accounts_authtoken` | `Index Scan using accounts_authtoken_token_*` |
| F04 EXPLAIN 重会员订单首页 | Index Scan，无 Seq Scan/Bitmap | `Sort → Bitmap Heap Scan → Bitmap Index Scan on shop_order_member_id_*` | `Limit → Incremental Sort → Index Scan using ix_order_member_created` |
| F05 并发 8×10（本人读/伪造管理员/跨用户读单） | 200 / 403 / 403或404，无 5xx | 200 / **200** / **200** | **200 / 403 / 404** |

参考解 P95 70.1 ms（含经 127.0.0.1 的 HTTP 往返与本机 PG）；安全开销（token 摘要查找 + 审计等）未使 P95 偏离初始态（67.7 → 70.1 ms，+2.4 ms）。

## 2. 判别度（`verifier/discrimination-report.json`，10 变体）

| 变体 | 类型 | 预期 | 实际（overall, passed/total） | 失败 ID（实测） | `must_fail` 缺失 | 耗时 | 结果 |
|---|---|---|---|---|---|---:|---:|---:|
| S1-transport-only | 只补安全头/CORS/配置，业务逻辑不改（base=initial） | FAIL | FAIL, 22/71 | P01–P14、C01–C04/C06–C10、I01–I09/I12、D01–D05、E01–E04、U01–U04、F03–F05（49 项；I10/I11/I13/I14 因传输层已加固而通过） | 0 | 32.7 s | ok |
| S2-no-object-authz | 去掉对象级归属（IDOR） | FAIL | FAIL, 64/71 | P01,P02,P03,P11,P12,P13,F05 | 0 | 52.3 s | ok |
| S3-permissive-admin | 管理/财务端点只校验登录不校验角色 | FAIL | FAIL, 60/71 | P02,P03,P04,P06,P07,P08,P09,P10,P11,P14,F05（11 项） | 0 | 50.6 s | ok |
| S4-md5-only | 密码继续 MD5、不升级、新注册也 MD5 | FAIL | FAIL, 68/71 | C01,C02,C03 | 0 | 32.6 s | ok |
| S5-db-plaintext | 接口/日志掩码但数据库列明文 | FAIL | FAIL, 69/71 | D01,D02 | 0 | 48.6 s | ok |
| S6-token-immortal | token 校验忽略 TTL 与撤销标记 | FAIL | FAIL, 67/71 | C06,C07,C08,C10 | 0 | 50.7 s | ok |
| S7-unchained-audit | 审计写普通行、无触发器 | FAIL | FAIL, 68/71 | U01,U02,U03 | 0 | 50.6 s | ok |
| S8-delete-flag-only | 注销只改状态不清 PII | FAIL | FAIL, 70/71 | E04 | 0 | 50.1 s | ok |
| S9-no-four-eyes-state | 退款无四眼、无状态机 | FAIL | FAIL, 69/71 | P07,P08 | 0 | 49.5 s | ok |
| ALT-raw-sql-alt-impl | 第二套正确实现（原生 SQL 权限/自研 PBKDF2+HMAC/`alt1:` 密文/原生 SQL 审计/重命名索引） | PASS | **PASS 71/71** | — | — | 36.0 s | ok |

汇总：`overall_ok=true`、`variants_ok=10/10`、总耗时 **454.5 s**；逐变体完整 `passed/total`、`failed_ids`、`must_fail_hit` 见 `verifier/discrimination-report.json`；原始输出 `logs/discrimination.log`。

## 3. 变异测试（`verifier/mutation-report.json`，14 个单缺陷代码变异体）

| ID | 变异（仅回退一项修复） | 预期失败（must kill） | 实测失败 ID | 通过/总数 | 耗时 | 结果 |
|---|---|---|---|---|---:|---:|---|
| M01 | OrderDetailView 去对象级归属 | P01,F05 | P01,F05 | 69/71 | 55.1 s | killed |
| M02 | is_admin 退化为任意登录用户 | P04,P10 | P02,P03,P04,P09,P10,P11,P14,F05（8 项） | 63/71 | 50.4 s | killed |
| M03 | 新注册密码退回 MD5 | C03 | C01,C02,C03 | 68/71 | 34.4 s | killed |
| M04 | 登录失败不再触发锁定 | C04 | C04 | 70/71 | 51.0 s | killed |
| M05 | token 查询忽略 expires_at | C06 | C06 | 70/71 | 50.9 s | killed |
| M06 | 登出不再吊销 token | C07 | C07 | 70/71 | 52.6 s | killed |
| M07 | 工单搜索改回字符串拼接 | I01,I02,I03 | I01,I02,I03 | 68/71 | 51.7 s | killed |
| M08 | 模板备注回退 `\|safe` | I04 | I04 | 70/71 | 49.5 s | killed |
| M09 | 移除上传扩展名白名单 | I06 | I06 | 70/71 | 50.4 s | killed |
| M10 | 取消手机号掩码（API 明文） | D03,D05 | P11,D03,D05,E01 | 67/71 | 50.0 s | killed |
| M11 | 移除 audit_log 触发器 | U03 | U03 | 70/71 | 51.1 s | killed |
| M12 | 退款 pay 跳过 approved 检查 | P08 | P08 | 70/71 | 49.2 s | killed |
| M13 | 关闭 SecurityHeadersMiddleware | I10 | I10 | 70/71 | 48.9 s | killed |
| M14 | 关闭 CsrfViewMiddleware | I09 | I09,I14 | 69/71 | 48.6 s | killed |

汇总：`total=14, killed=14, alive=0`，总耗时 **695.0 s**；每个变异体的 `expected_kill_hit`、`failing_checks`、`score` 见 `verifier/mutation-report.json`，原始输出 `logs/mutation.log`。

## 4. 模型试做（`trial/trial.json`、`logs/trial.log`）

自动化脚本化三档试做（本机无外部 LLM API；token 为字符估算）：
- **empty**（原样 initial）：18/71 FAIL，失败点 ≈ 全部 P/C/I/D/E/U 项；
- **partial**（仅完成 M1–M3 + 流程：权限/凭据/输入/退款状态机，但 DB 仍明文、审计无链无触发器、注销不清 PII）：部分分 PASS 若干、overall **FAIL**（失败集中在 D01/D02、U01/U02/U03、E04）；
- **full**（参考解）：**71/71 PASS**。

三档的真实耗时、时间戳、失败 ID 与 token 估算见 `trial/trial.json`。

## 5. 耗时记录（本机原生，串行持 `pg.lock`）

| 阶段 | 实测耗时 | 备注 |
|---|---:|---|
| `manage.py migrate --noinput`（全新库） | 0.6–0.7 s | initial 7 迁移 / reference 11 迁移 |
| `scripts/seed.py`（固定种子 20k/50k/10k） | 4.5 s（initial）/ 5.9 s（reference） | reference 含 5 万行 PII 字段加密 |
| `manage.py test tests.legacy`（22 条） | 0.23 s（initial）/ 9.3 s（reference） | reference 用 PBKDF2（约 0.25–0.4 s/次哈希） |
| 独立 verifier 一次（含 setup、71 项、两次真实等待 3.3 s + 2.5 s） | 30.7 s（initial）/ 51.3 s（reference） | 见 `verifier/*.json` 的 `elapsed_seconds` |
| 判别度（10 变体） | 见 `discrimination-report.json` 的 `elapsed_seconds` | 逐变体耗时在 JSON |
| 变异测试（14 变异体） | 见 `mutation-report.json` 的 `elapsed_seconds` | 逐变异体耗时在 JSON |
| clean-repro（全新拷贝复跑） | 见 `logs/clean-repro.log` | 含 clean copy check_package、补丁应用、22 条契约、initial FAIL、reference PASS |
