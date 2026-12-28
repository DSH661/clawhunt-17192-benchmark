# repro.md — 复现指南（原生 PostgreSQL 16.10 实测；Docker/Harbor 未在本机执行）

## 0. 本机环境（所有实测数字的来源）

- OS：Windows 11（x64 10.0.26100）；Python 3.12.10（venv）；Django 5.2.20；djangorestframework 3.18.3；psycopg 3.3.11；pytest 9.2.0。
- PostgreSQL 16.10 原生实例：`127.0.0.1:54329`，trust，`postgres` 用户，`log_statement=all`（日志文件 `pg/pglogs/postgresql.log`）。
- 无 Docker / docker compose / make / bash 工具链：`Dockerfile`、`docker-compose.yml`、`Makefile`、`solution/solve.sh`、`tests/test.sh` 仅做静态校验
  （`bash -n` / 文本审查），**未在本机执行**；下面的命令均为造题机上真正跑过的原生路径。

## 1. 运行参考解判分（原生）

```powershell
$py = "python"        # Python 3.12 with Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11
$env:PYTHONUTF8 = "1"
cd <package root>     # directory that contains task.toml and verifier/

# 参考解：期望 71/71 PASS（exit 0）
& $py -X utf8 verifier\run_verifier.py --target solution\reference --out verifier\report.json

# 初始态（空提交）：期望 18/71 PASS、53 FAIL（exit 1）
& $py -X utf8 verifier\run_verifier.py --target task\initial --out verifier\initial-report.json

# 判别度（9 个偷懒变体必须命中 must_fail；ALT 必须 71/71 PASS）≈ 9–10 分钟
& $py -X utf8 verifier\check_discrimination.py --out verifier\discrimination-report.json

# 变异测试（14 个定向变异体必须被杀）≈ 10–12 分钟
& $py -X utf8 tools\mutate_tests.py --out verifier\mutation-report.json
```

`run_verifier.py` 自带隔离：把目标目录复制到临时目录 → 新建一次性数据库 `ssv_*` → 子进程执行 `manage.py migrate`
与 `scripts/seed.py` → 启动目标自身 `manage.py runserver 127.0.0.1:<随机端口> --noreload` → 仅通过 HTTP + 独立 psycopg 连接 + PostgreSQL 语句日志检查 →
结束自动停进程、删库、清临时目录（`--keep` 可保留现场）。

> 运行判分/变异/判别度时请独占本机 PostgreSQL（共享 `pg.lock` 目录锁），避免其它进程写语句日志导致 SQL 计数审计串扰。

## 2. 手工检查 initial / reference 工作区（不使用 verifier）

```powershell
$env:SECURESHOP_DB_HOST="127.0.0.1"; $env:SECURESHOP_DB_PORT="54329"; $env:SECURESHOP_DB_USER="postgres"; $env:SECURESHOP_DB_PASSWORD=""
$env:SECURESHOP_SECRET_KEY="local-dev-secret-key-0123456789abcdef0123456789abcdef0123456789"
$env:SECURESHOP_DB_NAME="secureshop_manual"

cd <package root>\task\initial
& $py -X utf8 scripts\ensure_db.py              # 幂等建库
& $py -X utf8 manage.py migrate --noinput
& $py -X utf8 scripts\seed.py                    # 固定种子 20k/50k/10k（initial 约 4.5s，reference 约 6s）
& $py -X utf8 manage.py test tests.legacy -v 1   # 22 条既有契约
& $py -X utf8 manage.py runserver 127.0.0.1:8000 --noreload
```

应用参考解补丁：
```powershell
git apply --check ..\..\solution\reference-solution.patch   # 在 task/initial 的干净副本内执行
git apply ..\..\solution\reference-solution.patch
```
（本机生成与校验命令见 `logs/patch-apply.log`：patch 80,253 字节，21 个文件，应用后与 `solution/reference/` 67 个文件逐字节一致。）

## 3. Docker / Harbor 路径（提供但**未在本机执行**）

- `environment/Dockerfile`：`python:3.12-slim` 镜像 + `pip install -r requirements-dev.txt` + 复制工作区；数据库使用独立 `postgres:16` 服务。
- `task/initial/docker-compose.yml`：`postgres:16`（`log_statement=all` + healthcheck）+ web 服务。
- `solution/solve.sh`：在任务工作区应用 `solution/reference-solution.patch`（`git apply -p1`；无 git 时回退 `patch -p1`）。
- `tests/test.sh`：`python verifier/run_verifier.py --target "${TARGET:-/workspace}" --out "${OUT:-/tmp/report.json}"`。
- Harbor 运行器（任务容器 + verifier 容器）本机未安装，以上脚本只做了 `bash -n` 语法校验；真实判分证据全部来自 §1 的原生路径。

## 4. 预期结果速查（真实实测，原始输出在 `logs/`）

| 命令 | 结果 | 日志/报告 |
|---|---|---|
| `verifier\run_verifier.py --target solution\reference` | 71/71 PASS（~51 s，其中 setup 7.4 s） | `logs/verifier-reference.log`、`verifier/report.json` |
| `verifier\run_verifier.py --target task\initial` | 18/71 PASS、53 FAIL（~31 s） | `logs/verifier-initial.log`、`verifier/initial-report.json` |
| `verifier\check_discrimination.py` | 9/9 偷懒变体命中 must_fail + ALT 71/71 PASS（overall_ok=true） | `logs/discrimination.log`、`verifier/discrimination-report.json` |
| `tools\mutate_tests.py` | 14/14 变异体被杀（killed=14, alive=0） | `logs/mutation.log`、`verifier/mutation-report.json` |
| `tools\check_package.py` | 5/5 parts present + manifest ok | `logs/check_package.log`、`package-report.json` |
| `build\17192\clean_repro.py`（外部脚本） | 全新临时目录拷贝 → 独立 DB → initial/reference 复跑 + 打包自检 OK | `logs/clean-repro.log` |
