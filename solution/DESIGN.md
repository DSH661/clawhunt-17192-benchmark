# DESIGN.md — SecureShop 参考解设计（#17192 / #08179）

> 参考解 = `solution/reference/`；相对 `task/initial/` 只改 21 个文件（见 `solution/reference-solution.patch`，80 KB，67 个文件应用后与 reference 逐字节一致）。
> 设计目标：在**不破坏 22 条既有契约与种子业务金标准**的前提下，让独立 verifier 71 项检查全部通过；并保持实现可替换（ALT 用原生 SQL/自研密码学通过同套判分）。

## 1. 总体分层

```
请求 → SecurityMiddleware → SessionMiddleware → CommonMiddleware
     → CorsAllowlistMiddleware → SecurityHeadersMiddleware → CsrfViewMiddleware
     → XFrameOptionsMiddleware → RequestLogMiddleware → URL/DRF APIView
DRF：BearerAuthentication（摘要/过期/撤销/状态校验）→ IsMember → View
View → permissions.py（RBAC + 对象级归属）→ ORM/事务(select_for_update / advisory lock) → audit.append（哈希链）
Model 字段：EncryptedCharField（PII 字段级加密）→ PostgreSQL 16（触发器保护 audit_log）
```

## 2. 权限与对象级归属（`apps/common/permissions.py` + 各 views）

- 角色来自数据库 `accounts_member.role`（`owner/support/finance/admin`）；**不再读取 `X-Admin` 头**。
- 统一函数：`is_admin`、`is_finance`、`can_read_member`、`can_access_address`、`can_read_order`、`can_cancel_order`、`can_view_ticket`、`can_manage_refund`。
- 约定：未认证 → DRF `NotAuthenticated` 401（`BearerAuthentication.authenticate_header` 返回 `Bearer`）；已认证无权限 → 403；
  对非本人对象统一返回 404（`{"detail": "not found"}`），不泄露对象存在性；管理接口角色不符 → 403。
- 退款 `approve/pay`：`can_manage_refund` = `role ∈ {finance, admin}` 且 `actor.id != refund.requested_by_id`（四眼原则）；
  状态机 `pending → approved → paid`，事务内 `select_for_update()`，越级/重复 409。
- 改价：仅 admin；`total_cents ≥ 0` 整数、`reason.strip()` 非空否则 400；事务内更新并写审计。
- 订单取消：本人或 admin；`pending/paid → cancelled`，否则 409；`select_for_update` 后再判状态。

## 3. 凭据与会话（`apps/common/crypto.py`、`auth.py`、`apps/accounts/views.py`）

- 新密码/改密：Django `make_password`（PBKDF2-SHA256，`pbkdf2_sha256$...`）。
- 旧 `md5$salt$md5(salt:password)` 仍可登录（`constant_time_compare`）；成功后若 `needs_password_upgrade` 则 `hash_password` 覆盖写回（透明升级）。
- 登录限速：`LoginAttempt(email, ip)` 唯一约束；先查 `locked_until > now` → 429 + `Retry-After`（向上取整秒）+ 审计 `login_locked`；
  失败计数 +1，达到 `MAX_LOGIN_FAILURES` 时 `locked_until = now + LOCKOUT_SECONDS`；过期后清零；成功删除计数行。
- Token：`new_token()` = `secrets.token_hex(32)`（64 hex chars 明文只回给客户端一次）；DB 只存 `sha256(raw)` 64 位十六进制（唯一索引），
  带 `expires_at = now + TOKEN_TTL_SECONDS`、`revoked_at`；`lookup_token` 过滤 `revoked_at IS NULL AND expires_at > now` 且会员 `status='active'`。
- 轮换/吊销：登录成功先吊销该会员全部未吊销 token 再签发新 token；`logout` 吊销当前 token；API 改密与 cookie 改密均吊销全部 token。
- `POST /api/me/password`：校验旧密码（403）、新密码 ≥8（400），事务内更新哈希 + 吊销 + 审计。

## 4. 输入与传输（`apps/support/views.py`、模板、`middleware.py`、`settings.py`、`ops/views.py`、`urls.py`）

- 搜索：`WHERE subject LIKE %s ESCAPE '\'`，`%`/`_`/`\` 先转义，参数列表传参（psycopg 服务端占位符）。
- XSS：`templates/tickets/detail.html` 用 `{{ n.body }}`（Django 自动转义）；JSON 接口保持原文（契约）。
- 上传：`folder` 仅允许空或 `[A-Za-z0-9_-]{1,32}`（否则 400）；扩展名白名单 `.png/.jpg/.jpeg/.gif/.pdf/.txt`（否则 400）；
  空文件 400、超 `MAX_UPLOAD_BYTES` 413；落盘名 `uuid4().hex + ext`，原始名只存 `os.path.basename` 并截断 200；下载按工单归属，`attachment` + `application/octet-stream` + nosniff。
- 中间件（参考解 MIDDLEWARE 顺序）：`CorsAllowlistMiddleware`（仅允许列表回显 Origin + Vary；OPTIONS 预检只在允许时给 CORS 头，否则 204 无 CORS 头）、
  `SecurityHeadersMiddleware`（nosniff、X-Frame-Options DENY、Referrer-Policy no-referrer、CSP `default-src 'self'; frame-ancestors 'none'; base-uri 'self'`、Permissions-Policy、COOP）、
  `RequestLogMiddleware`（`request method=... path=... status=... elapsed_ms=...`，不记录 query/body）。
- CSRF：`CsrfViewMiddleware` 生效；`account_login_view` / `account_password_view` 去掉 `@csrf_exempt`；表单模板已含 `{% csrf_token %}`；DRF APIView 走 Bearer（DRF 自身 csrf_exempt）。
- 生产配置：`DEBUG` 默认 0；`DEBUG=0` 且无 `SECRET_KEY` → `ImproperlyConfigured`；`ALLOWED_HOSTS` 默认 `127.0.0.1,localhost,testserver`；
  `FORCE_HTTPS` 控制 `SECURE_SSL_REDIRECT / SESSION_COOKIE_SECURE / CSRF_COOKIE_SECURE / HSTS(31536000, includeSubDomains, preload)` 等；
  `SECURE_CONTENT_TYPE_NOSNIFF=True`、`X_FRAME_OPTIONS="DENY"`、`SECURE_REFERRER_POLICY="no-referrer"`、`SECURE_PROXY_SSL_HEADER`。
  在 `DEBUG=0 + FORCE_HTTPS=1 + 强 SECRET_KEY + ALLOWED_HOSTS` 下 `manage.py check --deploy` 0 告警。
- 500：`handler500 = "apps.ops.views.server_error"` 返回 `{"detail":"internal error"}`；`readyz` 失败日志不回显异常细节。

## 5. PII 三层脱敏

- **数据库**：`apps/common/fields.py::EncryptedCharField` + `crypto.encrypt_field/decrypt_field`：
  密钥由 `SECRET_KEY` 经 HMAC-SHA256 派生 `enc_key` 与 `mac_key`；12B 随机 nonce + HMAC-SHA256 计数器密钥流异或 + 16B 标签；文本格式 `v1:` + urlsafe base64(nonce|ct|tag)。
  `get_prep_value` 加密（已带 `v1:` 前缀不重复加密）、`from_db_value` 解密；旧明文行（无前缀）原样返回直至数据迁移。
  迁移 `accounts/shop/support 0002` 用 `RunPython` 就地加密历史明文 PII（新库为空操作）；`seed.py` 通过 ORM `bulk_create` 写入，因此 20,000 会员 / 19,996 地址 / 10,000 工单全部密文落库。
- **接口**：`mask_phone`（`138****0001`）、`mask_id_number`（`110***********0101`）、`mask_bank_card`（`**** **** **** 0001`）、`mask_email`（`u***@example.test`）；
  `/api/me`、`/api/members/<id>`、`/api/admin/members`、订单详情/列表、地址、工单详情/列表、导出全部改用 `*_masked` 键，删除原明文字段（旧契约要求的键除外）。
- **日志**：登录/注册/退款/上传/注销/请求日志只记录 `mask_email` / `mask_phone` / 内部数字 id；密码、原始 token、证件号、银行卡永不入日志。

## 6. 不可变哈希链审计（`apps/auditlog/`）

- 模型新增 `prev_hash`、`entry_hash`（char64）与 `ix_audit_action_ts`；迁移 `0002` 末尾 `RunSQL` 创建 `audit_log_immutable()` 触发器（`BEFORE UPDATE OR DELETE … RAISE EXCEPTION … ERRCODE=check_violation`）；
  `backfill_chain` RunPython 为已有行补链（新库为空操作）。
- `audit.append(actor_id, action, object_type, object_id, detail)`：事务内 `pg_advisory_xact_lock(7719201)` 串行化 → 读最后 `entry_hash`（无则 `"0"*64`）→
  `detail` 规范 JSON（`ensure_ascii=False, sort_keys=True, separators=(",", ":")`）→ `ts=timezone.now()` → `sha256(prev|ts|actor|action|object_type|object_id|detail)` → INSERT。
- `verify_chain()` 逐行重算并返回 `{ok,count,head[,broken_at]}`；`/api/admin/audit/verify` 仅 admin；`AdminAuditEntryView.patch/put/delete` 一律 405。
- 埋点动作：`member_registered`、`login_success`、`login_failed`、`login_locked`、`logout`、`password_changed`、`address_created/updated`、`order_cancelled`、`refund_requested/approved/paid`、`order_price_changed`、`ticket_created`、`ticket_note_added`、`attachment_uploaded`、`member_exported`、`member_deleted`。
  所有 detail 仅含掩码/内部 id/金额等非敏感字段。

## 7. 数据主体权利（`ExportMeView`、`DeleteMeView`）

- 导出：顶层键恰好 `{profile,addresses,orders,refunds,tickets,generated_at}`；各列表按 id 升序；只含掩码字段；写 `member_exported` 审计。
- 注销：事务内更新会员（`deleted+<id>@example.invalid`、`已注销用户`、PII 清空、`status=deleted`、随机不可用口令）、地址（`已注销`/空电话/空详址）、工单（空联系电话）、吊销全部 token，
  保留订单与金额；写 `member_deleted` 审计（含 `orders_kept`）；返回 `{"status":"deleted","orders_kept":N}`。

## 8. 性能与容量

- 索引：`accounts_authtoken.token` 唯一索引（覆盖 token 查找）；`shop_order(member, -created_at)` 复合索引 `ix_order_member_created`；`ix_ticket_member_created`、`ix_refund_status_order`、`ix_audit_action_ts`、`ix_token_member_revoked`。
- 查询：`OrderDetailView` `select_related("member","address")`；认证 `select_related("member")`；`/api/me` 仅 1 次 token 查询（+1 次 `set_config TimeZone` 计入日志共 2 条语句），订单详情 5 条语句。
- 实测（`solution/BENCHMARKS.md`）：/api/me P95 = 70.1 ms（预算 400）；F02 2/5 条语句；F03 token 查找 Index Scan；F04 重会员订单页 `Incremental Sort → Index Scan using ix_order_member_created`；F05 并发 8×10：本人读 200、伪造管理员 403、跨用户读 404、无 5xx。

## 9. 可替换性（ALT）

`verifier/variants/ALT-raw-sql-alt-impl/` 给出第二套结构不同的正确实现（71/71 PASS）：
原生 SQL（cursor）实现权限查询；自研 `pbkdf2_sha256$rounds$salt$b64` 编码、HMAC 密钥 token 摘要、`alt1:` 密文格式（16B nonce + SHA-512 密钥流 + 16B 标签）；
原生 SQL 写审计链（不同 advisory lock id、`INSERT ... RETURNING id`）；所有索引/约束重命名（`alt_*`）。说明判分只约束契约行为，不绑定参考解实现。
