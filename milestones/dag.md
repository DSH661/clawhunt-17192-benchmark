# dag.md — 子任务依赖图（Mermaid + 文本）

## Mermaid

```mermaid
flowchart TD
    M0["M0 基线复现与金标准<br/>G11 + R3 通过；初始 18/71"]
    M1["M1 权限矩阵与对象级归属<br/>P01–P15"]
    M2["M2 凭据与会话<br/>C01–C10（含 token 唯一索引）"]
    M3["M3 输入与传输加固<br/>I01–I14"]
    M4["M4 PII 三层脱敏 + 审计链<br/>D01–D05, U01–U04"]
    M5["M5 退款/改价流程 + 数据主体权利<br/>P07–P09, E01–E04"]
    M6["M6 性能索引 + 并发 + 全量打包<br/>R01–R03, F01–F05, 71/71, check_package 5/5"]
    AUD["验证仪式（横切）<br/>verifier 71 项 / 判别度 S1–S9+ALT / 变异 14 / clean-repro"]

    M0 --> M1
    M1 --> M2
    M2 --> M3
    M3 --> M4
    M4 --> M5
    M1 --> M5
    M2 --> M6
    M4 --> M6
    M5 --> M6
    M0 -. "基线日志" .-> AUD
    M6 --> AUD
```

## 文本 DAG（依赖边：A -> B 表示 B 依赖 A）

```
M0 -> M1 -> M2 -> M3 -> M4 -> M5 -> M6
M1 -> M5      (退款/改价的对象级归属校验在 M1 落地，M5 组合状态机)
M2 -> M6      (token 唯一索引/登录限速表在 M2 落地，F03 EXPLAIN 依赖其索引)
M4 -> M6      (PII 加密后的 seed / EXPLAIN 预算在 M6 验收)
M5 -> M6
M6 -> AUD     (AUD = 判分/判别度/变异/clean-repro/打包的最终验证仪式)
```

## 子任务 → 判分 ID → 参考解文件 对照

| 子任务 | 判分 ID | 参考解文件（增量） |
|---|---|---|
| 角色与归属函数 | P01–P06,P10–P13 | `apps/common/permissions.py` |
| 退款四眼 + 状态机、改价 | P07–P09 | `apps/shop/views.py`（Refund* / AdminOrderPriceView / RefundCreateView） |
| 审计只追加接口 | P14、U01–U03 | `apps/auditlog/views.py`、`audit.py`、`0002` 迁移（触发器） |
| 未认证 401 | P15 | DRF `BearerAuthentication` + `IsMember`（`apps/common/auth.py`） |
| 密码/PBKDF2/升级 | C01–C03、C10 | `apps/common/crypto.py`、`apps/accounts/views.py` |
| 限速锁定 | C04–C05 | `apps/accounts/views.py`、`LoginAttempt`（`0002`） |
| token TTL/吊销/轮换/摘要 | C06–C09 | `apps/common/auth.py`、`apps/accounts/views.py`、`0002` |
| SQLi / XSS | I01–I04 | `apps/support/views.py`、`templates/tickets/detail.html` |
| 上传白名单/穿越/大小/UUID/下载 | I05–I08 | `apps/support/views.py` |
| CSRF | I09 | `apps/accounts/views.py`、`settings.py` |
| 安全头 / CORS / 错误封装 / 生产配置 | I10–I14 | `apps/common/middleware.py`、`settings.py`、`urls.py`、`apps/ops/views.py` |
| PII 加密 / 掩码 / 日志脱敏 | D01–D05 | `apps/common/fields.py`、`crypto.py`、`models.py` 三处、`accounts/views.py`、`shop/views.py`、`support/views.py` |
| 审计链内容/独立性/不可篡改 | U01–U04 | `audit.py`、`audit/views.py`、`0002` 迁移 |
| 导出 / 注销 | E01–E04 | `apps/accounts/views.py`（ExportMeView / DeleteMeView） |
| 既有契约回归 / 金标准 | G01–G11、R01–R03 | 全部文件（不得破坏） |
| 性能/并发/索引 | F01–F05 | `models.py` 三处 + `0002` 迁移、`select_related`、视图 |
