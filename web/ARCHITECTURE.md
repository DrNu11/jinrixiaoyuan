# 架构说明

## 0. 范围

单管理员、自托管。一个操作者管理自己的账号，服务只在本机/内网或带认证的入口后面运行。
不含注册、不含第三方账号托管、不含任何绕过逻辑。

## 1. 现有脚本入口（不改动）

| 入口 | 文件 | 说明 |
|---|---|---|
| CLI | `main.py` | argparse 子命令 `login / list / sign / status`，`--headless` 静默模式 |
| GUI | `app.py` | tkinter 桌面版 |
| 业务核心 | `core.py` | `CpdailyClient`：加密、登录、任务、签到 |
| 现役脚本 | `sign_final.py` | 已验证可用的全自动签到（基于 `cpdaily.py`） |
| 会话模块 | `cpdaily.py` | `Cpdaily`：登录 + 会话保持 |

**Web 层不重写这些文件。** `sign_final.py` 通过适配器调用，命令行模式继续可用。

## 2. 分层

```
浏览器 (React SPA)
   │  HTTPS
   ▼
Caddy ──► FastAPI (api)          ← 只做 CRUD，不跑长任务
             │
             ├──► PostgreSQL      ← 账号、任务、审计、设置
             └──► Redis           ← 队列 + 状态缓存 + SSE pub/sub
                     │
                     ▼
                  Worker            ← 独立进程，跑 sign_final
                     │
                     ▼
              sign_final.py         ← 原有脚本，未改动
```

## 3. 各层职责

### Web API 层 (`web/backend/app/`)
- 认证、鉴权、输入校验、DTO 序列化
- 创建 / 查询 / 取消 / 重试任务
- **不执行**任何长任务，只入队
- 统一错误格式 `{"error": {"code", "message", "detail"}}`

### 任务调度层
- API 写入 `tasks` 表（`pending`）→ 投递 Redis Stream
- Worker `BRPOP` 消费 → 置 `running` → 调适配器 → 置终态
- 状态机：`pending → running → success | failed | cancelled`
- 超时：Worker 侧 `SIGALRM` / 子进程 kill
- 取消：Redis 标志位，Worker 轮询
- 重试：新 task 记录 `retry_of`，不覆盖原记录
- 幂等：同 `(account_id, task_type, 业务日期)` 唯一约束

### 数据存储层 (PostgreSQL)
| 表 | 内容 |
|---|---|
| `admin` | 管理员（Argon2 密码哈希） |
| `account` | 账号（凭据 **AES-GCM 加密**，只存密文） |
| `task` | 任务（状态、时间、耗时、参数摘要、错误） |
| `task_log` | 日志行（按 task_id 分区，TTL 清理） |
| `audit_log` | 创建/取消/重试/登录等操作留痕 |
| `setting` | 超时、重试、日志保留等 |

### 实时日志通道
- `GET /api/v1/tasks/{id}/events` → **SSE**
- Worker 每行日志 `PUBLISH task:{id}` → API 订阅 Redis 转发
- 前端断线自动重连（`Last-Event-ID` 续传）
- 离开页面取消订阅；服务端限单任务日志 2MB / 保留 N 天

### 前端页面结构
```
/login                 登录
/                      Dashboard（状态、今日、成功率、最近任务）
/tasks/new             任务执行（选账号、dry-run、超时、重试、实时日志）
/tasks/:id             任务详情（脉冲轨道、时间线、日志、错误）
/accounts              账号配置
/history               历史（筛选、搜索、导出）
/settings              系统设置
```

### 公网部署结构
```
Internet ──► Caddy (443, 自动 HTTPS)
               ├── /            → frontend 静态
               ├── /api/*       → api:8000
               └── /health      → api:8000
             postgres / redis：不暴露端口，仅 compose 内网
```

## 4. 技术栈

沿用现有 Python，不引入第二语言。

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11 + FastAPI + SQLAlchemy 2.0 (async) + asyncpg |
| 队列 | Redis 7 Stream + pub/sub |
| 前端 | React 18 + TS + Vite + Tailwind + TanStack Query + React Router + Zod |
| 反代 | Caddy 2（自动 HTTPS） |
| 部署 | Docker Compose |

## 5. 安全约束

- 凭据 **AES-GCM** 加密入库，密钥来自环境变量；API 永不回传明文
- 前端不把凭据写 `localStorage`；会话走 `HttpOnly; Secure; SameSite=Lax` Cookie
- 登录失败限流；CSRF 双提交 Cookie
- 审计日志覆盖：登录、账号增删改、任务创建/取消/重试
- 日志与错误响应统一脱敏（密码、Cookie、Token 一律 `***`）
- 不做：验证码绕过、风控绕过、批量滥用、隐藏后台

## 6. 与原有脚本的适配边界

`web/backend/app/runner/adapter.py` 是唯一接触原有脚本的地方：
- 以**子进程**方式调 `sign_final.py`（隔离、可 kill、可超时）
- 通过 stdout 行协议回传进度（`[1] 登录 OK` → 结构化事件）
- 凭据经环境变量传入，不落盘、不进 argv（避免 `ps` 泄漏）
