# baseline.md — 初始缺陷、合成数据与基线数字（#17192 / #08179）

## 1. 合成数据（固定种子 `20260101`）

| 表 | 行数 | 说明 |
|---|---:|---|
| accounts_member | 20,000 | 4 名合成员工（admin / finance / finance2 / support，id 1–4）+ 19,996 名合成客户（id 5–20,000） |
| shop_address | 19,996 | 每位客户 1 条收货地址（receiver_phone 同客户手机号） |
| shop_coupon | 200 | `WELCOME15`（15%/5000 分）、`SAVE10`、`VIP20`、`OLD5`（inactive）+ 196 张 |
| shop_order | 50,000 | 客户 idx1（会员 5）持有 302 单（含首 300 单 + seq 20296/40292），其余按确定性轮转 |
| shop_orderitem | 50,000 | 每单 1 行；`sku=SKU-{seq%500:04d}` |
| shop_refund | 300 | paid / approved / pending 三态混合 |
| support_ticket | 10,000 | 每 10 单 2 条主题为「退款进度咨询」（共 2,000 条） |
| support_ticketnote | 13,333 | 每单 1 条客户描述，1/3 工单多 1 条客服回复 |
| support_attachment | 2,000 | 元数据（无实体文件） |
| accounts_authtoken | 20,000 | 种子占位 token（`seed<md5>`） |
| audit_log | 0 | 初始为空（initial 无审计写入；参考解在运行期追加） |

金标准：`verifier/goldens.json`（由该确定性种子推得，不依赖任何目标响应）：
- `orders_sum_total_cents = 4866633222`；会员 5 订单数 **302**，首页 20 个 id：`[40292, 20296, 300, 299, …, 283]`；
- 订单 299：`SO20260000299 / refunded / 217968 分 / qty=3 × 72656`；订单 300：`SO20260000300 / completed / 125679 分 / WELCOME15`；
- 工单搜索「退款进度咨询」：50 条，前 8 个 id `[6,10,16,20,26,30,36,40]`；`WELCOME15`：15% / 5000 分 / active。

## 2. initial workspace 故意保留的缺陷（12 类）

1. **IDOR/越权**：`GET /api/orders/<id>`、`/api/addresses/<id>`、`/api/tickets/<id>`、`/api/members/<id>`、取消他人订单、给他人订单建退款、给他人工单加备注/上传/下载附件均无归属校验。
2. **管理接口伪造**：`/api/admin/*` 与退款 `approve/pay` 只检查 `X-Admin: 1` 请求头（`apps/common/permissions.py::is_admin`）。
3. **弱密码**：`md5$<salt>$<md5(salt:password)>`（无迭代、无升级）。
4. **无登录限速**：不统计失败次数、不锁定。
5. **Token 缺陷**：明文入库、无 `expires_at/revoked_at`、登出为 no-op、登录不轮换。
6. **SQL 注入**：`TicketSearchView` 用 f-string 拼 `LIKE '%q%'`。
7. **存储型 XSS**：`templates/tickets/detail.html` 用 `{{ n.body|safe }}`。
8. **上传缺陷**：客户端 `folder` 直接 `os.path.join`（`../../` 穿越）、无扩展名白名单、无大小限制、原始文件名落盘、下载不校验归属。
9. **传输/配置**：`CorsWildcardMiddleware` 恒回 `Access-Control-Allow-Origin: *`、无安全响应头、`DEBUG` 默认 `1`、`SECRET_KEY` 弱默认、`ALLOWED_HOSTS=*`、cookie 表单 `@csrf_exempt`、500 输出 Django 调试页（含 Traceback/路径）。
10. **PII 明文**：`phone/id_number/bank_card/receiver_phone/contact_phone` 明文入库；`/api/me` 等返回全字段；登录/退款日志打印手机号、银行卡、密码。
11. **审计可改**：`audit_log` 为普通表、管理接口可 PATCH/DELETE、无哈希链、无触发器、多数动作不写审计。
12. **合规/流程缺失**：`/api/me/export` 仅返回 profile；`/api/me/delete` 只把 `status` 改成 `inactive`（PII 全部保留、旧密码仍可登录）；退款 approve/pay 无四眼原则与状态机；改价不要求 `reason`；缺复合索引（`accounts_authtoken.token`、`shop_order(member,-created_at)` 等）。

## 3. 基线实测（原生 PostgreSQL 16.10，固定种子）

| 指标 | initial | reference |
|---|---:|---:|
| 既有契约测试 `manage.py test tests.legacy` | 22 pass / 0 fail（0.23 s） | 22 pass / 0 fail（~9 s，PBKDF2） |
| `migrate`（全新库） | 0.6 s（7 个迁移） | 0.7 s（11 个迁移） |
| `scripts/seed.py` | 4.5 s | 5.9 s（50k 行 PII 字段加密） |
| 独立 verifier | **18 / 71 PASS，53 FAIL（overall FAIL）** | **71 / 71 PASS（overall PASS）** |
| 失败/通过分组 | 过：G(11) P15 R(3) F01 F02 C05；失败：P 14 项、C 9 项、I 14 项、D 5 项、E 4 项、U 4 项、F03 F04 F05 | 全部 9 组通过 |
| `GET /api/me` P95（25 次） | 67.7 ms | 70.1 ms（预算 400 ms） |
| SQL/请求（PG 日志审计） | /api/me=2，/api/orders/＝5 | /api/me=2，/api/orders/＝5（预算 5 / 8） |
| token 查找 EXPLAIN | `Seq Scan on accounts_authtoken` | `Index Scan using accounts_authtoken_token_*` |
| 重会员订单首页 EXPLAIN | `Sort` → `Bitmap Heap Scan`（成员外键单列索引） | `Incremental Sort` → `Index Scan using ix_order_member_created` |
| 并发 8×10（本人读/伪造管理员/跨用户读） | 200 / **200** / **200** | 200 / 403 / 404 |

原始输出：`logs/verifier-initial.log`、`logs/verifier-reference.log`、`verifier/initial-report.json`、`verifier/report.json`。

## 4. 参考解改动概览（21 个文件，见 `solution/reference-solution.patch`）

- 新增：`apps/common/fields.py`（`EncryptedCharField`）、`apps/auditlog/audit.py`、4 个 `0002_*` 迁移（含数据迁移与审计只追加触发器）。
- 重写：`secureshop/settings.py`、`apps/common/{crypto,permissions,auth,middleware}.py`、`apps/accounts/{models,views}.py`、`apps/shop/{models,views}.py`、
  `apps/support/{models,views}.py`、`apps/auditlog/{models,views}.py`、`apps/ops/views.py`、`secureshop/urls.py`、`templates/tickets/detail.html`。
- 只改少量业务语义：既有 22 条契约测试与种子排序/金标准完全不变。
