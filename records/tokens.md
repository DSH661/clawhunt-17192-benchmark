# tokens.md — token 记录（#17192，**估算**）

- 方法：Character-based estimate: tokens ≈ chars / 4（中英混合文本经验值）。造题机未接入模型计费/usage 遥测，因此本表为【估算】而非平台实测；实际模型用量以运行该题包的模型 API 返回为准（Harbor 运行器可用 records/trajectory_template.json 记录实际 tokens_in/tokens_out）。
- 造题机没有接入外部 LLM API，因此没有平台级 usage 遥测；本表如实标注为估算，实际用量以 Harbor 运行时模型返回为准（`records/trajectory_template.json` 提供实际 tokens 字段）。

| 阶段 | 输入字符(估) | 输出字符(实测字节) | tokens_in(估) | tokens_out(估) | 说明 |
|---|---:|---:|---:|---:|---|
| S0 读单与素材 | 18000 | 1500 | 4500 | 375 | 订单全文/经验文件/模板目录结构与关键工具代码 |
| S1 initial workspace | 22000 | 87523 | 5500 | 21880 | output=task/initial 全部源码字节数 |
| S2 reference 参考解 | 30000 | 122486 | 7500 | 30621 | output=solution/reference 全部源码字节数 |
| S3 verifier/金标准/变体 | 26000 | 170947 | 6500 | 42736 | output=verifier 除 variants 外字节数 |
| S4 正式判分（调试+最终） | 40000 | 6000 | 10000 | 1500 | 4 次 reference 调试 + 1 次 initial + 1 次 reference 最终判分日志阅读 |
| S5 判别度（10 变体） | 20000 | 9000 | 5000 | 2250 | 变体生成脚本 + 报告/日志阅读 |
| S6 变异测试（14 变异体） | 15000 | 7000 | 3750 | 1750 | mutate_tests.py + 报告阅读 |
| S7–S10 试做、里程碑、反作弊、记录、文档、clean-repro 与打包 | 60000 | 101759 | 15000 | 25439 | output=全部文档/清单字节数（含 README/TASK/DESIGN/BENCHMARKS/rubric/milestones/trial/audit/records） |
| **合计** | **231000** | **506215** | **57750** | **126551** | 总计约 **184301 tokens（估算）** |

## 模型试做三档的 token 估算（trial/trial.json）

| 档位 | tokens_in(估) | tokens_out(估) | 实测结果 |
|---|---:|---:|---|
| empty (initial workspace, untouched) | 1800 | 350 | 18/71 FAIL |
| partial (M1-M3 + workflows only; DB plaintext, audit unchained, erasure keeps PII) | 16000 | 4200 | 65/71 FAIL |
| full (solution/reference, complete fix) | 32000 | 9100 | 71/71 PASS |
