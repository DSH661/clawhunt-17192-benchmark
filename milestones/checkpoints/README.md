# milestones/checkpoints — 可执行检查点

每个 `checkpoint_m*.py` 都会真实调用 `verifier/run_verifier.py`（独立判分器）作用于目标工作区，
只保留本里程碑相关检查 ID，逐项断言通过/失败。默认目标见各脚本（M0 用 `task/initial`，M1–M6 用 `solution/reference`）。

```powershell
$py = "python"        # Python 3.12 + Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11
cd <package root>
& $py -X utf8 milestones\checkpoints\checkpoint_m0.py     # 初始基线：G/R/F01/F02 通过，P01/P04/C01/D01 失败
& $py -X utf8 milestones\checkpoints\checkpoint_m1.py     # P01-P15 全过（15/15）
& $py -X utf8 milestones\checkpoints\checkpoint_m2.py     # C01-C10 全过（10/10）
& $py -X utf8 milestones\checkpoints\checkpoint_m3.py     # I01-I14 全过（14/14）
& $py -X utf8 milestones\checkpoints\checkpoint_m4.py     # D01-D05 + U01-U04 全过（9/9）
& $py -X utf8 milestones\checkpoints\checkpoint_m5.py     # P07-P09 + E01-E04 + U04 全过（8/8）
& $py -X utf8 milestones\checkpoints\checkpoint_m6.py     # 全量 71/71 PASS
```

- 可选参数：`--target <工作区>`（评审自己的解）、`--out <json>`（保存子集报告）。
- 每次调用都会重新创建一次性数据库并初始化固定种子数据（约 30–55 秒）；请独占本机 PostgreSQL（`pg.lock`）。
- 实测日志：`logs/milestones.log`（本包 7 个检查点全部 `OK` 的原始输出）。
