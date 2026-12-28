# UNIQUENESS.md — 原创性与差异化说明（#17192 / #08179）

## 1. 与已有题包的区别

| 题包 | 领域 / 主题 | 技术栈 | 核心判分维度 | 与本包的关系 |
|---|---|---|---|---|
| #20190 | 订单对账报表 API 性能优化 | Django + PostgreSQL | 44 项：金标准、功能、SQL 预算、P95、并发、EXPLAIN、判别度 | 同一套工程方法（四件套 + 独立 verifier + 判别度 + MANIFEST），主题完全不同（性能 vs 安全合规） |
| #19484 | 缺陷修复（FastAPI + React） | FastAPI + React | 44 项功能/回归/并发 | 无重叠 |
| #19259 | 功能开发（Electron 桌面端） | Electron + Node | 64 项行为/UI 交互 | 无重叠 |
| 本包 #17192 | **安全加固与合规改造（电商交易）** | Django + DRF + PostgreSQL 16 | **71 项：RBAC/IDOR 权限矩阵、凭据/会话、注入/XSS/上传/CSRF/CORS/安全头、PII 三层脱敏、哈希链审计、数据主体权利、审批流、EXPLAIN/并发+SLO 式预算** | 新领域、新判分体系 |

## 2. 本包独有设计

1. **漏洞-修复-判分三段闭环**：initial 故意保留 12 类真实缺陷（22 条既有契约测试仍全过），
   reference 在只改 21 个文件的前提下逐项修复；独立 verifier 71 项检查中 initial 仅过 18 项、
   reference 71/71，形成强区分度（53 项安全断言专为本题原创）。
2. **四眼原则 + 退款状态机 + 拒绝自批**：退款审批引入 requester ≠ approver、pending→approved→paid
   的 409 状态机与 DB 唯一/索引约束，属于真实财务合规场景，非通用模板。
3. **PII 三层脱敏（DB/日志/接口）**：字段级加密（stdlib-only 的 HMAC 流加密 + 完整性标签）、
   访问日志/业务日志脱敏过滤、接口按角色输出四类掩码金标准；verifier 用独立 psycopg
   对 20,000 行原始字节扫描 + 日志文件扫描 + 12 项掩码金标准零容差。
4. **可独立重算的不可变审计链**：`prev_hash|ts|actor|action|object_type|object_id|detail`
   的 SHA-256 哈希链 + PostgreSQL BEFORE UPDATE/DELETE 触发器；verifier 独立重写同一规范并
   尝试 SQL 篡改。链规范由 TASK.md 公开，实现可替换（ALT 用原生 SQL 重写并通过）。
5. **数据主体权利（DSR）**：`/api/me/export` 与 `/api/me/delete` 的可验证导出/匿名化删除，
   保留财务记录（订单数量/总额不变）+ 审计留痕 + token 吊销。
6. **Harbor 合规扩展件**：task.toml / instruction.md / environment / solution/solve.sh /
   tests/test.sh、7 个里程碑 + Mermaid DAG + 7 个可执行检查点、真实时间戳/等待/token 记录、
   模型试做记录、反作弊审计清单。
7. **判别度 9+1**：S1–S9 九种偷懒/不完整实现均被各自 `must_fail` 精准杀死；ALT 第二套正确实现
   （原生 SQL 权限、另套 PBKDF2/HMAC/密文格式、原生 SQL 审计链、重命名索引）71/71 全过；
   另有 14 个定向代码变异体的变异测试报告。

## 3. 声明

本包未接受任何第三方资助或素材授权；无嵌套第三方代码；数据 100% 合成；如发现与既有公开
题目存在相似之处，均属通用 Web 安全最佳实践层面的独立实现，不构成对任何受版权保护作品的复制。
