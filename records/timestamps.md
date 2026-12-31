# timestamps.md — 真实时间戳 / 等待时长记录（#17192，UTC）

- 来源：`records/timeline.json`（JSON 报告的 generated_at_utc/elapsed_seconds + `logs/clean-repro.log` 时间戳 + 工件 mtime，全部为造题机真实运行）。
- `wait_seconds`：判分器内部真实等待 = 每次 verifier 运行 C04/C05 登录锁定等待 3.3 s + C06 token TTL 等待 2.5 s = 5.8 s；`pg.lock` 串行等待实测 0 s（无争用，仅在后台任务间排队）。

| 阶段 | 开始 (UTC) | 结束 (UTC) | 耗时 (s) | 等待 (s) | 说明 |
|---|---|---|---:|---:|---|
| S0 读单与基线核对（#17192 订单/旧 env/环境） | 2026-12-28T06:09:28Z | 2026-12-28T06:15:48Z | 380.2 | 0.0 | 读取订单全文/素材/bid 草稿，确认 PG16/venv 依赖 |
| S1 initial workspace + 22 条遗留契约 + 迁移/seed 首跑 | 2026-12-28T06:15:48Z | 2026-12-28T06:19:05Z | 196.5 | 0.0 | Django 工程/4 应用/种子脚本/遗留测试/模板；makemigrations、migrate（0.6s）、seed（4.5s，20k/50k/10k）与 22 tests（0.23s）首跑通过 |
| S2 reference 参考解 + 4 个 0002 迁移 | 2026-12-28T06:19:05Z | 2026-12-28T06:24:06Z | 301.1 | 0.0 | 重写 settings/crypto/permissions/auth/middleware/views/audit/fields 与数据迁移/触发器；migrate+seed（5.9s）+22 tests（9.3s）实跑通过 |
| S3 独立 verifier 71 项 + 金标准 + 变体/ALT + 调试 | 2026-12-28T06:24:06Z | 2026-12-28T06:35:07Z | 661.1 | 5.8 | common/actors/9 检查模块/run_verifier/check_discrimination/10 变体/金标准；3 轮 reference 调试（含 3.3s 锁定等待与 2.5s token TTL 等待）并完成 patch 生成与校验 |
| S4a 正式判分：task/initial（空提交） | 2026-12-28T06:35:07Z | 2026-12-28T06:35:38Z | 30.7 | 5.8 | verifier/initial-report.json：18/71 PASS、53 FAIL（setup 6.37s） |
| S4b 正式判分：solution/reference（参考解） | 2026-12-28T06:35:37Z | 2026-12-28T06:36:29Z | 51.2 | 5.8 | verifier/report.json：71/71 PASS（setup 7.42s） |
| S5 判别度 10 变体（S1–S9 + ALT） | 2026-12-28T06:36:35Z | 2026-12-28T06:44:10Z | 454.5 | 58.0 | overall_ok=true：9 个偷懒变体全部命中 must_fail；ALT 71/71 PASS；总耗时 454.5s |
| S6 变异测试 14 个单缺陷变异体（M01–M14） | 2026-12-28T06:44:24Z | 2026-12-28T06:55:59Z | 695.0 | 81.2 | killed=14 / alive=0；耗时 695.0s（含按顺序等待 pg.lock 释放后启动） |
| S7 模型试做三档（empty / partial / full） | 2026-12-28T06:56:01Z | 2026-12-28T06:58:10Z | 129.0 | 17.4 | empty 18/71 FAIL；partial（M1–M3+流程）65/71 FAIL（D01/D02/U01/U02/U03/E04）；full 71/71 PASS |
| S8 里程碑检查点 M0–M6 实跑 | 2026-12-28T06:58:10Z | 2026-12-28T07:03:48Z | 338.3 | 40.6 | checkpoint_m1..m6 全过（30.8+52.5+51.1+51.2+50.9+51.6+49.9s 量级）；m0 修正 _lib 分组断言后重跑 30.9s 通过；logs/milestones.log 7 个 OK |
| S9 遗留契约/bench/evidence 佐证 | 2026-12-28T07:03:48Z | 2026-12-28T07:04:13Z | 25.0 | 0.0 | 全新副本 legacy tests（initial 0.6s / reference 9.6s）；bench.py 实测 /api/me、/api/orders/300、/api/orders?page=1；evidence EXPLAIN 对比 |
| S10 clean-repro（全新拷贝）+ 打包固定点（package-report/check_package.log/MANIFEST） | 2026-12-28T07:06:03Z | 2026-12-28T07:08:19Z | 136.7 | 0.0 | clean copy manifest ok → 补丁应用 → 22 tests → initial 18/71 FAIL → reference 71/71 PASS（90.3s）→ 记录/打包自检不动点 |

总计：墙钟耗时约 **3531.3 s（0.98 h）**，其中有意等待 214.6 s。

## verifier 单次运行内部实测
- initial：elapsed_seconds=30.71，setup_seconds=6.37（migrate+seed+ANALYZE+启动 runserver 7s 内）；含 25 次 P95 采样、并发 8×10、R01 遗留 22 tests（0.2s）与 5.8s 真实等待。
- reference：elapsed_seconds=51.25，setup_seconds=7.42；R01 遗留 22 tests 约 9 s（PBKDF2 1,000,000 轮）。
- 判别度 10 变体：elapsed_seconds=454.5；变异 14 变异体：elapsed_seconds=695.0；试做三档：empty=31.1s, partial=48.3s, full=49.6s。

## V2 真实模型试做（rework 第 1 轮）时间戳

- 模型会话：`2026-12-31T13:44:17.336Z` → idle `2026-12-31T13:53:43.626Z`（566.29 s，`idle_outcome=succeeded`，OpenCode 会话 `ses_d33a7dffaffe0GwuMina0YkbHo`）。
- 独立判分：报告生成 `2026-12-31T13:55:06Z`，`elapsed_seconds=49.31`，`setup_seconds=8.0`，overall=PASS 71/71（`trial/model-trial/verifier-report.json`、`logs/model-trial-verifier.log`）。
- 明细时间线：`trial/model-trial/process.md`、`trial/model-trial/transcript.json`；汇总：`logs/model-trial.log`。
