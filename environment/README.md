# environment/ — Harbor 环境说明

- `Dockerfile`：构建 agent 工作镜像（`python:3.12-slim` + 依赖 + `task/initial` 复制到 `/workspace`）。
  需要旁挂一个 PostgreSQL 16 服务（`docker-compose.yml` 见 `task/initial/`，服务名 `db`）。
- 本机（造题机）**没有 Docker**：本目录的 Dockerfile 与 `solution/solve.sh`、`tests/test.sh` 未在容器里执行，
  只做了静态校验；全部实测证据来自原生 PostgreSQL 16.10 + Python 3.12（见 `task/docs/repro.md`、`logs/`）。
- 判分：`tests/test.sh` 默认对 `/workspace` 运行 `verifier/run_verifier.py`（也会在独立临时目录 + 全新数据库里执行，不改动 `/workspace`）。
