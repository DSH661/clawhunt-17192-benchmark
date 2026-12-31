# tokens.md — token 记录（#17192；脚本化阶段为估算，V2 真实模型试做为实测）

- 方法：Character-based estimate: tokens ≈ chars / 4（中英混合文本经验值）。造题机未接入模型计费/usage 遥测，因此本表为【估算】而非平台实测；实际模型用量以运行该题包的模型 API 返回为准（Harbor 运行器可用 records/trajectory_template.json 记录实际 tokens_in/tokens_out）。
- 造题机没有接入外部 LLM API，因此 S0–S10 阶段的表为**估算**；V2（rework 第 1 轮）已运行一次真实独立模型试做，其 token 直接取自 OpenCode 会话数据库（实测，非估算），见文末 §V2。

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


## V2 真实模型试做 token（实测，非估算；trial/trial.json::model_trial）

来源：OpenCode 会话 SQLite 数据库 `~/.local/share/opencode/opencode.db` 的 `session_v2` / `session_message`（只读导出，原始字段，未做字符换算）。

| 口径 | input | output | reasoning | cache_read | cache_write | cost |
|---|---:|---:|---:|---:|---:|---:|
| `session_v2` 会话累计 | 268620 | 36994 | 44440 | 2588928 | 0 | 0.0 |
| 逐条 assistant 消息求和 | 164584 | 34393 | 44439 | 2587136 | 0 | 0.0 |

- 模型：`opencode/deepseek-v4.1-flash-free`（provider `opencode`，variant `max`），免费模型，cost 0.0。
- 会话：`ses_d33a7dffaffe0GwuMina0YkbHo`；2026-12-31T13:44:17.336Z → idle 13:53:43.626Z（566.29 s）；38 消息（1 user + 36 assistant + 1 idle）、100 parts、63 次工具调用。
- 明细：`trial/model-trial/session-meta.json`、`trial/model-trial/transcript.json`（逐轮 tokens）、`logs/model-trial.log`。
- 说明：上面 S0–S10 与三档脚本化基线仍为字符估算口径，已在 `trial/TRIAL.md` 明确降级为补充基线（非模型试做）；V2 真实模型试做 token 为实测原始值。
