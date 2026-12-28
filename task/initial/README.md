# SecureShop — 电商会员与交易平台（initial workspace）

Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16 的合成电商会员/交易平台：
账号与登录、收货地址、订单、优惠券、退款、客服工单、附件、审计日志与管理接口。
本目录是 **initial workspace**（带缺陷的起点），`solution/reference` 是修复后的参考实现。

## 快速开始（原生 PostgreSQL 16，本机实测路径）

```powershell
$env:PYTHONUTF8 = "1"
$py = "python"
# 1. 指向可用的 PostgreSQL 16 实例（本机 127.0.0.1:54329，trust）
$env:SECURESHOP_DB_HOST = "127.0.0.1"; $env:SECURESHOP_DB_PORT = "54329"
$env:SECURESHOP_DB_USER = "postgres"; $env:SECURESHOP_DB_NAME = "secureshop_dev"
$env:SECURESHOP_SECRET_KEY = "local-dev-secret-key-0123456789abcdef0123456789abcdef"
& $py -X utf8 manage.py migrate --noinput
& $py -X utf8 scripts/seed.py            # 固定种子：20000 会员 / 50000 订单 / 10000 工单
& $py -X utf8 manage.py test tests.legacy -v 1   # 22 条既有契约测试
& $py -X utf8 manage.py runserver 127.0.0.1:8000 --noreload
```

环境变量：`SECURESHOP_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD`、`SECURESHOP_DEBUG`、
`SECURESHOP_SECRET_KEY`、`SECURESHOP_ALLOWED_HOSTS`、`SECURESHOP_LOG_FILE`、`SECURESHOP_MEDIA_ROOT`、
`SECURESHOP_TOKEN_TTL_SECONDS`、`SECURESHOP_MAX_LOGIN_FAILURES`、`SECURESHOP_LOCKOUT_SECONDS`、
`SECURESHOP_MAX_UPLOAD_BYTES`、`SECURESHOP_ALLOWED_ORIGINS`、`SECURESHOP_FORCE_HTTPS`。

`Dockerfile` / `docker-compose.yml` / `Makefile` 仅作参考（造题机无 Docker/make，未在本机执行）。
完整任务与契约见 `task/TASK.md`、`docs/baseline.md`、`docs/repro.md`。
