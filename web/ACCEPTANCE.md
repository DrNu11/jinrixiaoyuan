# 浏览器验收记录

验收环境：macOS 15.3 / Python 3.11.17 / Node 24.17.0 / Redis 8.10.2 / SQLite（本地替代 Postgres）
验收时间：2026-10-15 16:10–16:30（本地时间）

## 验收命令与结果

| # | 命令 | 结果 |
|---|---|---|
| 1 | `pytest tests -q` | **12 passed** |
| 2 | `npm run test` | **14 passed** |
| 3 | `npm run build` | **成功**，dist 254 KB JS / 11.5 KB CSS |
| 4 | `docker compose config` | YAML 合法；postgres/redis 无对外端口 |
| 5 | `curl /health` | `{"status":"ok","db":true}` |
| 6 | `python main.py --help` | 原命令行模式完好 |

## 端到端实测（真实 HTTP 请求）

| 步骤 | 请求 | 结果 |
|---|---|---|
| 登录 | `POST /api/v1/auth/login` | 200，下发 HttpOnly 会话 Cookie + CSRF Cookie |
| 错误密码 | 同上 | **401**（不区分账号不存在与密码错） |
| 无 CSRF 写操作 | `POST /api/v1/accounts` | **403** |
| 创建账号 | `POST /api/v1/accounts`（带 CSRF） | 201，响应为 `20*******91` / 设备号 `637A`，**密码不在响应中** |
| 创建任务 | `POST /api/v1/tasks` | 201，入队 |
| 幂等 | 同日重复提交 | 返回**同一条** task_uid，不产生重复 |
| Worker 执行 | 队列消费 | 置 `running` → 调用 `sign_final.py` → 置 `failed`（网络不可达） |
| 日志 | `GET /api/v1/tasks/{uid}` | 实时分级日志，traceback 折成 1 行 |
| 重试 | `POST /api/v1/tasks/{uid}/retry` | 新建记录，`retry_of` + `retry_count=1`；连续重试不撞唯一约束 |
| 鉴权 | `GET /api/v1/accounts` 未登录 | **401** |
| 校验 | `POST /api/v1/auth/login` 空参 | **400**，统一错误结构 |
| 兜底 | 不存在的路由 | **404** |

## 过程中发现并修复的缺陷

| # | 缺陷 | 影响 | 修复 |
|---|---|---|---|
| 1 | 幂等检查只覆盖 `pending/running/success`，但唯一约束是全局的 | 一条**失败**的任务会阻塞当天再次创建，返回 500 | 幂等检查覆盖全部状态；并加 `IntegrityError` 兜底回读 |
| 2 | 重试生成固定幂等键 `-rN` | 对同一任务重试两次会撞唯一约束 | 键加短随机后缀 |
| 3 | Python traceback 被逐行打成 40+ 条日志 | 日志不可读，淹没真正的错误 | 整块折叠 + 链式异常延迟收口 → **1 条** |
| 4 | `HTTPException` 未纳入统一错误格式 | 前端要处理两种错误形状 | 加 `HTTPException` 处理器 |
| 5 | `app/__init__.py` 缺失 | 包解析不稳定 | 补上 |

## 未验证项（诚实记录）

| 项 | 原因 |
|---|---|
| 一次**成功**的签到任务 | 验收时本机网络不通（DNS 把目标解析到保留网段 `198.18.0.209`，代理未生效）。任务链路本身已验证：登录失败被正确捕获、分级、折叠并置为 `failed` |
| Docker Compose 实际启动 | 本机 Docker 守护进程未运行；仅做了 YAML 结构校验 |
| HTTPS 证书签发 | 需要真实域名与公网服务器 |
| Playwright e2e | 需要同时起前后端；已写好用例，未在本机执行 |
