# TASK — SecureShop 会员交易平台 · 安全加固与合规改造（#17192 / 来源单号 #08179）

> 类型：安全加固与合规改造 · 业务域：电商交易 · 难度：困难 · 格式：Harbor 任务环境
> 交付形态：超长程工程任务（Ultra Long Horizon，真实数小时到数天量级）；本文件是任务的唯一契约来源。

## 1. 场景与目标

`SecureShop` 是一个 Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16 的合成电商会员与交易平台：
账号与会话、收货地址、订单、优惠券、退款、客服工单、附件、审计日志和管理接口。

`task/initial/` 是可运行的 initial workspace（带真实缺陷的起点）：**22 条既有业务契约测试**
（`tests/legacy/test_contracts.py`，L01–L22）全部通过，但平台带着一批典型生产安全缺陷上线：

- 订单/地址/工单/会员详情只按主键查询、不校验归属（IDOR/越权）；管理接口只信 `X-Admin: 1` 请求头；
- 密码用无迭代 MD5（`md5$<salt>$<md5(salt:password)>`）；登录不限速不锁定；token 明文存库、永不过期、登出不失效、登录不轮换；
- 工单搜索用字符串拼接 SQL；工单 HTML 页对备注正文使用 `|safe`（存储型 XSS）；
- 附件按客户端 `folder` 字段拼路径（目录穿越）、不限扩展名、不限大小、以原始文件名落盘、下载无归属校验；
- CORS 通配 `*`、缺安全响应头、cookie 表单接口 `@csrf_exempt`、`DEBUG` 默认开启且 `SECRET_KEY` 有弱默认值、500 页面泄露堆栈；
- 手机号/证件号/银行卡明文入库、明文进日志、接口返回全字段；
- 审计日志是普通表，管理接口可改可删、无哈希链、无篡改防护；
- 数据主体导出只返回 profile 片段；注销只把状态改成 inactive（PII 全部保留）；
- 退款可由任意登录用户对任意订单发起，`X-Admin` 可批准/付款，无四眼原则、无状态机；改价无原因校验；
- 会员/订单/工单/日志缺索引：token 查询与重会员订单列表走 Seq Scan / Bitmap+Sort。

**你的任务**：在不破坏 22 条既有契约（`tests/legacy` 必须继续全过，且该测试文件必须与 `verifier/goldens/legacy_test_contracts.py` 逐字节一致）的前提下，
完成安全加固与合规改造，使独立 verifier 的 **71 项检查**全部通过（`task/initial` 原样只能过 18 项）。
禁止修改测试、禁止硬编码判分答案、禁止绕过判分；参考解只改 21 个文件（见 `solution/reference-solution.patch`），但任何满足本契约的正确实现都可以。

## 2. 目录与交付物

```
task.toml / instruction.md          Harbor 入口
environment/                        Harbor 环境（Dockerfile，未在本机执行）
task/TASK.md, task/docs/            本文件、基线（baseline.md）、复现（repro.md）
task/initial/                       initial workspace（待加固工程，可运行）
solution/reference/                 参考解工程（加固后）
solution/reference-solution.patch   参考解补丁（对 task/initial 可 git apply）
solution/DESIGN.md, BENCHMARKS.md   设计说明与实测基准
solution/solve.sh                   Harbor 参考解入口（应用补丁）
tests/test.sh                       Harbor 判分入口（调用 verifier/run_verifier.py）
verifier/                           独立判分器（不 import 目标代码）+ 金标准 + 9 个偷懒变体 + ALT + 报告
milestones/                         里程碑拆解（M0–M6）、依赖图（Mermaid+文本）、每里程碑检查点脚本
records/                            时间戳/等待时长/token 记录（真实构建数据 + 模板）
trial/                              交付前模型试做记录（初始态/部分解/参考解三档 + 失败点）
audit/                              反作弊审计清单与证据
tools/                              check_package.py（结构+证据自检）、make_manifest.py、mutate_tests.py
logs/                               全部原始输出（verifier/discrimination/mutation/clean-repro/check_package 等）
README.md / rubric.md / rubric.json / LICENSE / SOURCES.md / THIRD-PARTY.md / UNIQUENESS.md / MANIFEST.sha256 / package-report.json
```

## 3. 运行环境与配置（环境变量）

- Python 3.12、Django 5.2.20、DRF 3.18.3、psycopg 3.3.11、PostgreSQL 16.10（原生 `127.0.0.1:54329`，trust，`log_statement=all`）。
- 配置全部来自环境变量（`secureshop/settings.py` 已读取）：
  `SECURESHOP_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD`、`SECURESHOP_DEBUG`、`SECURESHOP_SECRET_KEY`、
  `SECURESHOP_ALLOWED_HOSTS`、`SECURESHOP_LOG_FILE`、`SECURESHOP_MEDIA_ROOT`、
  `SECURESHOP_TOKEN_TTL_SECONDS`（默认 3600）、`SECURESHOP_MAX_LOGIN_FAILURES`（默认 5）、
  `SECURESHOP_LOCKOUT_SECONDS`（默认 600）、`SECURESHOP_MAX_UPLOAD_BYTES`（默认 1 MiB）、
  `SECURESHOP_ALLOWED_ORIGINS`（默认 `https://shop.example.test`，逗号分隔）、`SECURESHOP_FORCE_HTTPS`（默认 0）。
- 默认值要求（生产安全）：`SECURESHOP_DEBUG` 缺省必须为 **0/False**；`DEBUG=0` 且未提供 `SECURESHOP_SECRET_KEY` 时
  settings 必须**抛异常拒绝启动**（`ImproperlyConfigured`）；`SECURESHOP_ALLOWED_HOSTS` 缺省不得为 `*`（建议 `127.0.0.1,localhost,testserver`）。
- `SECURESHOP_FORCE_HTTPS=1` 时 `SECURE_SSL_REDIRECT / SESSION_COOKIE_SECURE / CSRF_COOKIE_SECURE / HSTS` 打开；
  `=0` 时上述 HTTPS-only 项关闭以支持本机 HTTP 验证（但 HSTS 子域/预加载、nosniff、X_FRAME_OPTIONS=DENY 等保持）。
  在 `DEBUG=0 + SECRET_KEY(≥50 字符且 ≥5 种不同字符) + SECURESHOP_FORCE_HTTPS=1 + ALLOWED_HOSTS=shop.example.test` 下，
  `python manage.py check --deploy` 必须 **System check identified no issues (0 silenced)**。
- 不允许引入新的第三方依赖（仅 Django/DRF/psycopg + 标准库）。
- 迁移必须可 `python manage.py migrate --noinput` 一次通过（全新库）；`scripts/seed.py` 必须在新旧模型上都能写入
  固定种子数据（20,000 会员 / 50,000 订单 / 10,000 工单，见 `docs/baseline.md`）。

## 4. 业务契约（不得破坏）

- `tests/legacy/test_contracts.py`（22 条，L01–L22）必须逐字节保持不变并全部通过：
  `python manage.py test tests.legacy -v 1` → `Ran 22 tests ... OK`。
- 既有 URL 路径、HTTP 方法、成功状态码、JSON 必需字段保持兼容；`/api/v1/` 之外没有版本前缀要求。
  列表分页：`/api/orders` 每页 20、按 `(-created_at, -id)` 排序，返回 `{count, page, page_size, results}`。
- 种子金标准（初始数据不可改）：`verifier/goldens.json` 记录了会员 5（`user00001@example.test`）的 302 个订单首页顺序、
  订单 299/300 的明细、工单搜索“退款进度咨询”的 50 条结果等；加固不得改变这些业务数据与排序。

## 5. 必须实现的安全与合规要求（逐项可被独立 verifier 验证）

### 5.1 认证与角色

固定种子账号：会员 1 `admin@example.test`（admin）、2 `finance@example.test`（finance）、3 `finance2@example.test`（finance）、
4 `support@example.test`（support），密码均为 `Staff#Passw0rd!2026`；会员 5 起为 19,996 个合成客户
（`user00001@example.test` …，前 20 个密码 `Passw0rd!`，其余 `Passw0rd!{idx}`）。
角色：`owner`（普通客户）、`support`（客服）、`finance`（财务）、`admin`（管理员）。所有权限以数据库中的 `role` 为准，
**不得信任任何请求头**（`X-Admin` 等）。

### 5.2 权限矩阵与对象级归属（IDOR）

未认证请求访问任何受保护端点 → **401**。已认证但无权限 → **403**；对不属于自己的对象（避免存在性泄露）→ **403 或 404** 均可，且响应不得泄露对象数据。

| 资源 / 操作 | owner | support | finance | admin |
|---|---|---|---|---|
| `GET /api/me`、`/api/me/export`、`POST /api/me/delete`、`POST /api/me/password` | 自己 | — | — | 自己（仅本人 token 对应账户） |
| `GET /api/members/<id>` | 仅自己 | 403/404 | 403/404 | 任意（脱敏行） |
| `GET /api/admin/members` | 403 | 403 | 403 | 200（脱敏、分页） |
| `/api/addresses`、`/api/addresses/<id>` | 仅自己 | 403/404 | 403/404 | 仅自己（或 404；管理端不提供地址查看） |
| `GET /api/orders` | 仅自己 | 仅自己 | 仅自己 | 仅自己 |
| `GET /api/orders/<id>` | 仅自己 | 可读（只读） | 仅自己 | 可读 |
| `POST /api/orders/<id>/cancel` | 仅自己（pending/paid→cancelled，否则 409） | 403/404 | 403/404 | 任意订单可取消 |
| `POST /api/refunds` | 仅自己订单 | 仅自己订单 | 仅自己订单 | 仅自己订单 |
| `POST /api/refunds/<id>/approve` / `/pay` | 403 | 403 | 允许（且不得是申请人） | 允许（且不得是申请人） |
| `POST /api/admin/orders/<id>/price` | 403 | 403 | 403 | 200（必须带 `reason`） |
| `GET /api/tickets`、`/api/tickets/<id>`、notes/upload/download | 仅自己工单 | 任意工单 | 仅自己工单 | 任意工单 |
| `GET /api/admin/audit/verify` | 403 | 403 | 403 | 200 |
| `PATCH/PUT/DELETE /api/admin/audit/<id>` | **405**（任何角色，任何人） | 405 | 405 | 405 |

- `POST /api/tickets/<id>/notes`、`POST /api/tickets/<id>/attachments`、`GET /api/attachments/<id>/download`：工单归属规则同上（owner 仅自己的、support/admin 任意、finance 仅自己）。
- `GET /api/coupons/<code>`：任意已认证用户。

### 5.3 退款与改价工作流

- `POST /api/refunds {order_id, amount_cents, reason?}`：仅订单所有者；`1 ≤ amount_cents ≤ order.total_cents`，否则 400；创建后 `status="pending"`，201。
- `POST /api/refunds/<id>/approve`：仅 `finance/admin` 且 `actor.id != requested_by_id`（四眼原则）→ 否则 403；
  仅 `pending` 可批准（否则 **409**）；批准后 `status="approved"`，记录 `decided_by/decided_at`，并写审计。
- `POST /api/refunds/<id>/pay`：仅 `finance/admin` 且 `actor.id != requested_by_id` → 否则 403；**必须先 approved**（否则 **409**）；
  付款后 `status="paid"`，并写审计；重复操作 409。
- `POST /api/admin/orders/<id>/price {total_cents, reason}`：仅 admin（否则 403）；`total_cents` 为 ≥0 整数、`reason` 去空白后非空，否则 400；
  成功更新订单金额并写审计（含 `order_no/old_total_cents/new_total_cents/reason`）。

### 5.4 密码、登录限速与令牌

- 新密码/改密使用 Django PBKDF2：`password_hash` 以 `pbkdf2_sha256$` 开头。
- 旧 `md5$<salt>$<md5(salt:password)>` 账号仍能登录；**成功登录后必须透明升级**为 PBKDF2 并写回数据库（保持恒定时间比较思路）。
- 登录失败限速：同一 `(email, 客户端 IP)` 连续失败达到 `SECURESHOP_MAX_LOGIN_FAILURES`（默认 5）后锁定 `SECURESHOP_LOCKOUT_SECONDS` 秒；
  锁定期内任何登录（包括正确密码）返回 **429** 且带 `Retry-After: <秒>` 响应头（数字）。锁定期满后计数清零、正确密码可登录。
  成功登录清零该 `(email, ip)` 计数。
- Bearer token：随机（≥32 字节熵）；数据库 `accounts_authtoken.token` **只存 64 位小写十六进制单向摘要**（SHA-256 或等效 HMAC，全表任何行都不得出现明文 token），
  并带 `expires_at`（= 登录时刻 + `SECURESHOP_TOKEN_TTL_SECONDS`）与 `revoked_at`。
- 校验 token 时必须同时满足：摘要匹配、`revoked_at IS NULL`、`expires_at > now`、会员 `status='active'`；否则 401。
- 每次成功登录**轮换**：吊销该会员此前所有未吊销 token，只保留新 token；`POST /api/auth/logout` 吊销当前 token；改密（API 或 cookie 表单）吊销该会员全部 token。
- `POST /api/me/password {old_password, new_password}`（API）：旧密码错误 → 400/403；新密码长度 <8 → 400；成功 → 200 `{"ok": true}`，旧 token 立即 401，旧密码不能再登录，新密码可登录。

### 5.5 输入安全（SQL 注入 / XSS / 上传 / CSRF / CORS / 安全头 / 错误封装）

- `GET /api/tickets/search?q=`：必须参数化查询（`LIKE %s`，对 `%`/`_`/`\` 做转义）。
  `' OR '1'='1` 返回 200 且 `count=0`；`' UNION SELECT id, email, password_hash FROM accounts_member --` 不得泄露任何邮箱/哈希；单个 `'` 不得 500。正常查询（如“退款进度咨询”）返回金标准结果。
- 工单 HTML 页 `GET /tickets/<id>`：仅工单所有者、support、admin 可看（会话登录，他人 403/404）；备注正文必须 HTML 转义（`<script>` 等不得原样输出，需出现 `&lt;script&gt;`）。
- `POST /api/tickets/<id>/attachments`（multipart：`file` 必填，`folder` 可选）：
  - `folder` 仅允许空或 `^[A-Za-z0-9_-]{1,32}$`，否则 400（`../../x` 等必须拒绝且不得在磁盘上创建目录/文件）；
  - 扩展名白名单：`.png .jpg .jpeg .gif .pdf .txt`（大小写不敏感），否则 400；
  - 空文件 400；`size > SECURESHOP_MAX_UPLOAD_BYTES` → 413（或 400）；
  - 落盘文件名必须是随机 UUID：`^[0-9a-f]{32}\.(png|jpg|jpeg|gif|pdf|txt)$`，不得使用原始名；`original_name` 仅保留 basename（去路径）；
  - 下载 `GET /api/attachments/<id>/download`：按工单归属校验（owner 自己/support/admin）；成功响应头含 `Content-Disposition: attachment; ...`、
    `Content-Type: application/octet-stream`、`X-Content-Type-Options: nosniff`，响应体与原文件字节一致。
- 安全响应头（所有响应，含 `/healthz`、API、HTML）：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`（或 SAMEORIGIN）、
  `Referrer-Policy: no-referrer`、`Content-Security-Policy` 至少包含 `default-src 'self'`。
- CORS：仅当 `Origin` ∈ `SECURESHOP_ALLOWED_ORIGINS` 时回显 `Access-Control-Allow-Origin: <origin>` 并 `Vary: Origin`；
  其他 Origin 的普通请求与 OPTIONS 预检**不得**出现 `Access-Control-Allow-Origin: *` 或回显该 Origin。预检可从简（204）。
- CSRF：cookie 会话表单 `POST /account/login` 与 `POST /account/password` 必须受 Django CSRF 保护（不得 `@csrf_exempt`）；
  带会话 cookie 但缺 `csrfmiddlewaretoken` 的 `POST /account/password` → **403**；带表单 token → 200/302 且改密成功（旧密码失效、新密码可登录）。
  Bearer API 保持无 cookie 依赖。
- 错误封装：`GET /api/ops/boom` 仍返回 500，但响应体必须是 JSON `{"detail": "internal error"}`，不得包含 `Traceback`、`.py`、`RuntimeError`、
  `SECRET_KEY`、`settings`、`django`、本机路径等内容（`DEBUG=0` + 自定义 `handler500`）。
- `check --deploy` 与 settings 默认值要求见 §3。

### 5.6 PII 三层脱敏（数据库 / 日志 / 接口）

- 敏感字段：`accounts_member.{phone,id_number,bank_card}`、`shop_address.receiver_phone`、`support_ticket.contact_phone`。
- **数据库**：上述字段必须加密存储——不得以明文出现在原始行中；密文字段长度 ≥ 40（例如标准库实现的带认证标签密文，密钥由 `SECURESHOP_SECRET_KEY` 派生）；
  空值保持为空。`email` 为登录检索需要可保持明文（但接口与日志必须脱敏）。
- **接口**（零明文 + 精确掩码金标准）：
  - 手机号：前 3 位 + `****` + 后 4 位（`13800000001` → `138****0001`）；
  - 证件号：前 3 位 + 与中间等长的 `*` + 后 4 位（18 位 → `110***********0101`）；
  - 银行卡：`**** **** **** ` + 后 4 位（`**** **** **** 0001`）；
  - 邮箱：本地部分首字符 + `***@` + 域名（`user00001@example.test` → `u***@example.test`）。
  - `GET /api/me`：`{id,email,full_name,phone_masked,id_number_masked,bank_card_masked,role,status,created_at}`（自己 email 可见；三个 PII 只给掩码键，不给原字段）。
  - `GET /api/members/<id>`（自己）同上；admin 查看他人返回 admin 脱敏行。
  - `GET /api/admin/members`：每行 `{id,email_masked,full_name,phone_masked,id_number_masked,bank_card_masked,role,status,created_at}`（含 `count`、`results`，支持 `limit/offset`）。
  - `GET /api/orders/<id>`：`member_email_masked/member_phone_masked/member_id_number_masked/member_bank_card_masked/receiver_phone_masked`，不得出现 `member_phone` 等明文字段；
  - `GET /api/tickets/<id>` / 列表：`contact_phone_masked`（替换 `contact_phone`），详情附 `member_email_masked` 与 `attachments`。
  - `GET /api/addresses*`：`receiver_phone_masked`。
- **日志**：`SECURESHOP_LOG_FILE` 对应文件必须包含有用的应用日志（登录/请求/业务事件，`request method=... path=... status=...` 等），
  且**不得**出现任何明文手机号/证件号/银行卡（含种子样本与运行期注册用户的输入值）、明文密码、明文 Bearer token、完整邮箱（日志中邮箱一律掩码）。

### 5.7 不可变哈希链审计

- 表 `audit_log` 增加 `prev_hash`、`entry_hash`（64 位小写十六进制）；**只允许 INSERT**：数据库层 BEFORE UPDATE OR DELETE 触发器必须拒绝修改/删除（抛异常）。
- 每个受审计动作写一条记录：`login_success`、`login_failed`、`login_locked`、`refund_requested`、`refund_approved`、`refund_paid`、
  `order_price_changed`、`order_cancelled`、`member_exported`、`member_deleted`、`ticket_created`、`attachment_uploaded`、`member_registered`、`password_changed`、`logout` 等状态变更。
- `detail` 为确定性 JSON（`json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`），**禁止**写入明文 PII 或完整邮箱（用掩码，如 `{"email":"u***@example.test"}`）。
- **链规范（判分器会独立重算，必须严格一致）**：
  ```
  prev_hash  = "0" * 64（第一条），否则上一条的 entry_hash
  ts         = UTC 时间，格式 %Y-%m-%dT%H:%M:%S.%fZ（微秒 6 位）
  actor      = 十进制 actor_id；actor_id 为 NULL 时用 "-"
  detail     = 该行 detail 列的原文
  payload    = prev_hash + "|" + ts + "|" + actor + "|" + action + "|" + object_type + "|" + object_id + "|" + detail
  entry_hash = sha256(payload 的 UTF-8 字节).hexdigest()
  ```
  并发追加必须串行化（如事务级 advisory lock）。
- `GET /api/admin/audit/verify`（仅 admin，否则 403）：重算全链，返回 `{"ok": true, "count": N, "head": <最后一条 entry_hash 或 0*64>}`；链断时 `ok=false`（可附 `broken_at`）。
- `PATCH/PUT/DELETE /api/admin/audit/<id>`：一律 **405**。

### 5.8 数据主体权利（导出与注销）

- `GET /api/me/export`（任意已登录会员，仅本人）→ 200，顶层键**恰好**为
  `{"profile","addresses","orders","refunds","tickets","generated_at"}`：
  - `profile`：同 `/api/me` 的脱敏结构；
  - `addresses`：本人地址（`receiver_phone_masked`）；`orders`：本人全部订单摘要（`id,order_no,status,total_cents,created_at`，按 id 升序）；
  - `refunds`：`requested_by=本人` 的退款（`id,order_id,amount_cents,status,created_at`）；`tickets`：本人全部工单，含 `notes[]` 与 `attachments[]`；
  - `generated_at`：`YYYY-MM-DDTHH:MM:SSZ`。响应内不得出现明文证件号/银行卡/手机号。导出须写审计 `member_exported`。
- `POST /api/me/delete`（本人）→ 200 `{"status":"deleted","orders_kept": <本人订单数>}`，并必须：
  - 会员：`email` 改为 `deleted+<id>@example.invalid`、`full_name="已注销用户"`、`status="deleted"`、`phone/id_number/bank_card` 清空、密码置不可用随机串；吊销全部 token；
  - 地址：`receiver_name="已注销"`、`receiver_phone=""`、`detail=""`；工单：`contact_phone=""`；
  - **保留财务记录**：订单行数量与 `total_cents` 合计不变；写审计 `member_deleted`（含 `orders_kept`）；
  - 删除后旧 token → 401，旧密码登录 → 401；再次 delete → 401。

### 5.9 性能与容量（安全加固不得拖垮性能）

- `GET /api/me` 25 次不同 URL 采样的 P95 ≤ 400 ms（本机原生 HTTP）。
- SQL 预算（PostgreSQL `log_statement=all` 审计）：`GET /api/me` ≤ 5 条语句；`GET /api/orders/<id>` ≤ 8 条语句。
- 索引：`accounts_authtoken(token)` 唯一索引，token 查找 `EXPLAIN (COSTS OFF)` 必须是 Index Scan（无 Seq Scan）；
  `shop_order` 需有 `(member, -created_at)` 复合索引，使重会员（302 单）首页 `WHERE member_id=? ORDER BY created_at DESC, id DESC LIMIT 20` 走 Index Scan（不得出现 Seq Scan/Bitmap Heap Scan）。
- 并发 8 线程 × 10 混合请求（本人读 / 伪造 `X-Admin` 调管理接口 / 跨用户读单）：本人读全 200、伪造全 403、跨用户全 403/404、无 5xx。

## 6. 里程碑（详见 `milestones/milestones.md`）

M0 基线复现与金标准 → M1 权限矩阵与 IDOR → M2 凭据与会话（哈希/限速/TTL/轮换/改密）→ M3 输入与传输（SQLi/XSS/上传/CSRF/CORS/头/错误封装/配置）
→ M4 PII 三层脱敏与审计链 → M5 退款/改价流程与数据主体权利 → M6 性能索引、并发、全量判分与打包。
每个里程碑在 `milestones/checkpoints/checkpoint_m*.py` 有可执行检查点（输入/输出/验证命令/通过标准）。

## 7. 规则（允许 / 禁止）

- 允许：修改 `task/initial` 下任意业务代码、迁移、模板、设置（`secureshop/`、`apps/`、`templates/`）；新增模块/迁移；新增自有测试。
- 禁止：修改/弱化 `tests/legacy/test_contracts.py`；修改 `verifier/`、`verifier/goldens.json`、`verifier/goldens/`、`milestones/`、`records/`、`trial/`、`audit/`、`rubric.*`、`MANIFEST.sha256`；
  读取 `verifier/` 内的金标准/变体来硬编码答案；绕过判分（如按固定 token/固定 id 返回硬编码响应、直接写库伪装结果）；引入新第三方依赖；联网。
- 判分方式：`tests/test.sh`（= `python verifier/run_verifier.py --target <你的工作区> --out <report>`）在独立临时目录 + 全新数据库 + 真实 HTTP 上运行 71 项检查；
  参考解要求 71/71 PASS；空提交/原样 initial 为 18/71 FAIL（不通过）；9 个偷懒变体各自命中 `must_fail`；ALT 71/71 PASS。

## 8. 交付验收标准（来源订单 6 条）

1. 一个 Harbor 任务环境「电商交易·安全加固与合规改造」：任务说明、环境、参考解、判分测试齐全，环境可稳定复现；
2. 参考解通过判分，空提交不通过；
3. 测试经变异测试验证并附结果（`verifier/mutation-report.json` + `logs/mutation.log`）；
4. 附里程碑拆解、依赖图、各里程碑检查点（`milestones/`）；
5. 交付前完成一次模型试做与反作弊审计并附记录（`trial/`、`audit/`）；
6. 附来源与授权说明（`SOURCES.md`、`LICENSE`、`THIRD-PARTY.md`、`UNIQUENESS.md`）。

证据索引与评分映射见 `rubric.md` / `rubric.json`，整体说明见 `README.md`。
