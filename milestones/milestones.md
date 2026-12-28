# milestones.md — 里程碑拆解（M0–M6）与各里程碑检查点

> 题号 #17192 / 来源单号 #08179 · 《SecureShop 会员交易平台 · 安全加固与合规改造》（Harbor 超长程任务）
> 子任务依赖图见 `milestones/dag.md`；每个里程碑的可执行检查点在 `milestones/checkpoints/checkpoint_m*.py`。
> 检查点输入/输出/验证命令/通过标准如下；全部检查点共用 `verifier/run_verifier.py`（独立判分器，不 import 目标代码）。

## 总览

| 里程碑 | 主题 | 主要改动文件（参考解） | 对应判分 ID | 检查点脚本 |
|---|---|---|---|---|
| M0 | 基线复现与金标准 | 无（initial） | G01–G11、R01–R03、F01–F02 应过；P01 应败 | `checkpoint_m0.py` |
| M1 | 权限矩阵与对象级归属（IDOR） | `apps/common/permissions.py`、`apps/accounts/views.py`、`apps/shop/views.py`、`apps/support/views.py`、`apps/shop/views.py::RefundCreateView` | P01–P15 | `checkpoint_m1.py` |
| M2 | 凭据与会话 | `apps/common/crypto.py`、`apps/common/auth.py`、`apps/accounts/views.py`、`apps/accounts/models.py`(+0002：LoginAttempt、expires/revoked)、`apps/common/middleware.py`(请求日志) | C01–C10 | `checkpoint_m2.py` |
| M3 | 输入与传输加固 | `apps/support/views.py`(搜索/上传/下载/页面)、`templates/tickets/detail.html`、`apps/common/middleware.py`、`secureshop/settings.py`、`secureshop/urls.py`、`apps/ops/views.py` | I01–I14 | `checkpoint_m3.py` |
| M4 | PII 三层脱敏与审计链 | `apps/common/fields.py`、`apps/common/crypto.py`、`apps/shop/models.py`(+0002)、`apps/support/models.py`(+0002)、`apps/auditlog/audit.py`、`apps/auditlog/models.py`(+0002 含触发器)、`apps/auditlog/views.py`、各 views 埋点 | D01–D05、U01–U04 | `checkpoint_m4.py` |
| M5 | 退款/改价流程与数据主体权利 | `apps/shop/views.py::Refund* / AdminOrderPriceView`、`apps/accounts/views.py::ExportMeView / DeleteMeView / ChangePasswordView`、`apps/auditlog/audit.py` 埋点 | P07–P09、E01–E04、U04 | `checkpoint_m5.py` |
| M6 | 性能索引、并发与全量交付 | `apps/shop/models.py`(+0002 `ix_order_member_created`/`ix_refund_status_order`)、`apps/support/models.py`(+0002 `ix_ticket_member_created`)、`apps/auditlog/models.py`(+0002 `ix_audit_action_ts`)、`apps/accounts/models.py`(+0002 token 唯一索引) | R01–R03、F01–F05、全量 71 项 | `checkpoint_m6.py` |

## 逐里程碑说明（输入 / 步骤 / 输出 / 验证命令 / 通过标准）

### M0 — 基线复现与金标准（约 0.5–1h）
- **输入**：`task/initial/` 原始工作区、`verifier/goldens.json`、本机 PostgreSQL 16.10。
- **步骤**：读 `task/TASK.md` 与 `docs/baseline.md`；跑 `manage.py migrate` + `scripts/seed.py` + `manage.py test tests.legacy`；
  跑 verifier 得到初始 18/71；记录失败清单。
- **输出**：基线日志（`logs/verifier-initial.log`）、缺陷清单。
- **验证命令**：`python milestones/checkpoints/checkpoint_m0.py`
- **通过标准**：G 组 11/11 与 R 组 3/3 全过、F01/F02 过；P01 为 FAIL（初始态确为带漏洞基线）。

### M1 — 权限矩阵与对象级归属（约 3–5h）
- **输入**：M0 完成；`apps/common/permissions.py`（初始全部 `return True` / `X-Admin`）。
- **步骤**：用数据库 `role` 实现 `is_admin/is_finance/can_*`；所有视图按 TASK.md §5.2 矩阵校验归属；
  未认证 401、越权 403、非本人对象 404（不泄露存在性）；`/api/members/<id>` 仅本人或 admin；`/api/admin/members` 仅 admin。
- **输出**：权限矩阵生效（P01–P15 全过）；`PATCH/DELETE /api/admin/audit/<id>` 返回 405。
- **验证命令**：`python milestones/checkpoints/checkpoint_m1.py [--target <workspace>]`
- **通过标准**：P01–P15 全部 PASS（15/15）。

### M2 — 凭据与会话（约 4–6h）
- **输入**：M1 完成；`apps/common/crypto.py`（MD5）、`apps/common/auth.py`（明文 token 查询）。
- **步骤**：PBKDF2 哈希（新注册/改密）；旧 md5 登录成功后透明升级；`(email, ip)` 失败计数 + 锁定（429 + Retry-After）；
  `LoginAttempt` 表与迁移；token 只存 64 位十六进制摘要并加 `expires_at/revoked_at` 与唯一索引；登录轮换、登出吊销、改密吊销；
  `POST /api/me/password` 实现；cookie 表单登录/改密接入同一套哈希与吊销（CSRF 在 M3 完成）。
- **输出**：C01–C10 全过；`accounts_authtoken.token` 唯一索引（M6 的 F03 依赖）。
- **验证命令**：`python milestones/checkpoints/checkpoint_m2.py`
- **通过标准**：C01–C10 全部 PASS（10/10）。

### M3 — 输入与传输加固（约 4–6h）
- **输入**：M2 完成；`apps/support/views.py`（拼接 SQL、上传原样落盘、`|safe` 模板）、`apps/common/middleware.py`（通配 CORS）、`settings.py`（DEBUG=1、弱 SECRET_KEY）。
- **步骤**：工单搜索参数化 + LIKE 转义；模板去掉 `|safe`；上传 `folder` 白名单、扩展名白名单、1 MiB 限额、UUID 落盘、basename 原名校验、下载归属与 `attachment/octet-stream/nosniff` 头；
  `SecurityHeadersMiddleware`（nosniff/DENY/no-referrer/CSP）；`CorsAllowlistMiddleware`；`CsrfViewMiddleware` + 去掉 `@csrf_exempt`；
  `settings.py` 生产默认（DEBUG=0、无 SECRET_KEY 抛错、FORCE_HTTPS 相关安全项、clickjacking 中间件）；`handler500` JSON 错误封装。
- **输出**：I01–I14 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m3.py`
- **通过标准**：I01–I14 全部 PASS（14/14）。

### M4 — PII 三层脱敏与审计链（约 8–12h，本题最重）
- **输入**：M1–M3 完成；PII 明文列与日志；`audit_log` 普通表。
- **步骤**：
  1) `EncryptedCharField`（stdlib HMAC 流加密 + 16B 标签 + `v1:` 前缀），给 5 个 PII 字段换字段并加数据迁移（旧明文行就地加密）；
  2) 掩码函数（手机/证件/银行卡/邮箱）与全部接口输出改造（`/api/me`、`/api/members/<id>`、`/api/admin/members`、订单详情、地址、工单、导出）；
  3) 日志全量脱敏（禁止明文 PII/密码/token/完整邮箱）+ 请求访问日志；
  4) 审计链 `apps/auditlog/audit.py`（advisory lock + 规范串 + SHA-256 前向链）、`AuditLog` 加 `prev_hash/entry_hash`、迁移加 `BEFORE UPDATE OR DELETE` 触发器；
     所有状态变更与登录/失败/锁定/导出/注销写审计（detail 只放掩码）；`/api/admin/audit/verify`（admin）+ 405 只追加。
- **输出**：D01–D05、U01–U04 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m4.py`
- **通过标准**：D01–D05 与 U01–U04 全部 PASS（9/9）。

### M5 — 退款/改价流程与数据主体权利（约 4–6h）
- **输入**：M4 完成；退款接口与 `ExportMeView`/`DeleteMeView` 仍是初始语义。
- **步骤**：退款创建校验订单归属与金额范围；`approve`/`pay` 仅 finance/admin 且申请人 ≠ 审批人（四眼原则），`pending→approved→paid` 状态机（越级/重复 409），
  事务内 `select_for_update`；改价要求 admin + 非空 `reason`；`/api/me/export` 六键 schema、计数/排序与独立 SQL 一致、只含掩码；
  `/api/me/delete` 匿名化会员/地址/工单、保留订单（数量与金额合计不变）、吊销 token、写 `member_deleted` 审计。
- **输出**：P07–P09、E01–E04、U04 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m5.py`
- **通过标准**：P07、P08、P09、E01–E04、U04 全部 PASS（8/8）。

### M6 — 性能索引、并发与全量交付（约 3–5h）
- **输入**：M1–M5 完成。
- **步骤**：补 `ix_order_member_created(member,-created_at)`、`ix_ticket_member_created`、`ix_refund_status_order`、`ix_audit_action_ts`、token 唯一索引；
  `select_related`/`prefetch` 控制 SQL 数；并发验证（8×10 混合）；全量 verifier 71/71；判别度 9 变体 + ALT；变异测试 14 变异体；
  clean-repro、check_package 不动点、MANIFEST。
- **输出**：`verifier/report.json` 71/71、`discrimination-report.json` overall_ok=true、`mutation-report.json` killed=14、`logs/` 全部原始输出。
- **验证命令**：`python milestones/checkpoints/checkpoint_m6.py`
- **通过标准**：全量 71/71 PASS；`tools/check_package.py --no-write` → `5/5 parts present` + `manifest: ok`。

## 依赖关系（Mermaid 图见 `milestones/dag.md`；文本 DAG 如下）

```
M0 ──▶ M1 ──▶ M2 ──▶ M3 ──▶ M4 ──▶ M5 ──▶ M6
              │                ▲
              └── token 唯一索引 ─┘（F03 依赖 M2 的索引）
M3 的中间件/配置 ──▶ M4 的请求日志脱敏（软依赖，可先 M4 后回填）
```

## 时间戳 / 等待时长 / token 记录

- 真实构建记录：`records/timeline.json`、`records/timestamps.md`（每阶段开始/结束 UTC、耗时、等待，含 `pg.lock` 串行等待与判分器内真实等待：锁定 3.3s、TTL 2.5s）。
- token 记录：`records/tokens.json`、`records/tokens.md`（逐阶段估算/实测 token 记录与换算方法；模型试做见 `trial/`）。
- 空白模板：`records/trajectory_template.json`（供 Harbor 运行器/解题模型记录 `stage/start_utc/end_utc/wait_seconds/tokens/tool_calls`）。
