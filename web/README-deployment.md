# 部署与运维

单管理员自托管。**上线前请通读第 7 节的使用边界。**

---

## 1. 前置条件

- 一台 Linux 服务器（2C2G 起），已装 Docker 与 Docker Compose 插件
- 一个域名（可选；只用 IP 也能跑，但没有 HTTPS）
- 服务器防火墙放通 `80` 与 `443`

---

## 2. DNS

在域名服务商处加一条 A 记录：

```
类型   主机   值
A      sign   <服务器公网 IP>
```

生效检查：

```bash
dig +short sign.example.com
```

---

## 3. 服务器防火墙

```bash
# ufw
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

# 或 firewalld
sudo firewall-cmd --permanent --add-service={ssh,http,https}
sudo firewall-cmd --reload
```

**不要**放通 `5432`（Postgres）和 `6379`（Redis）—— 它们在 compose 内网里，无需对外。

---

## 4. 环境变量

```bash
cp .env.example .env
```

逐项填写，其中三项**必须**改：

| 变量 | 说明 |
|---|---|
| `POSTGRES_PASSWORD` | 强随机密码 |
| `SECRET_KEY` | 会话签名密钥，随机长串 |
| `CREDENTIAL_KEY` | 凭据加密密钥，**必须** 32 字节 base64 |

生成 `CREDENTIAL_KEY`：

```bash
python3 -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"
```

首次部署时设 `BOOTSTRAP_ADMIN_PASSWORD`，**启动成功后立刻清空它并重启 api**：

```bash
# 登录一次确认能进，然后：
sed -i 's/^BOOTSTRAP_ADMIN_PASSWORD=.*/BOOTSTRAP_ADMIN_PASSWORD=/' .env
docker compose up -d api
```

> `CREDENTIAL_KEY` 一旦更换，已存的账号密码将无法解密，需要重新录入。**请把它备份到密码管理器。**

---

## 5. 启动

```bash
cd web

docker compose build
docker compose up -d
docker compose ps
```

全部 `healthy` 后：

```bash
curl -fsS http://localhost/health
# {"status":"ok","db":true}
```

浏览器打开 `https://sign.example.com`（本地测试用 `http://localhost`）。

Caddy 会自动向 Let's Encrypt 申请证书，首次签发约 10–30 秒。

---

## 6. 日常运维

### 看日志

```bash
docker compose logs -f api       # API 日志
docker compose logs -f worker    # Worker 日志（任务执行在这里）
docker compose logs -f caddy     # 访问日志
```

### 升级

```bash
git pull
docker compose build
docker compose up -d
docker compose ps
```

数据库表结构变更由应用启动时自动 `create_all` 完成，无需手工迁移。

### 回滚

```bash
git log --oneline -5                 # 找到上一个可用提交
git checkout <commit>
docker compose build && docker compose up -d
```

### 备份

数据库：

```bash
docker compose exec -T postgres \
  pg_dump -U cpdaily cpdaily | gzip > backup-$(date +%F).sql.gz
```

恢复：

```bash
gunzip -c backup-2026-10-15.sql.gz | \
  docker compose exec -T postgres psql -U cpdaily cpdaily
```

`.env`（含 `CREDENTIAL_KEY`）单独备份到密码管理器 —— **丢了就解不开已有凭据**。

建议加一条 cron：

```cron
0 4 * * * cd /opt/cpdaily/web && docker compose exec -T postgres pg_dump -U cpdaily cpdaily | gzip > /var/backups/cpdaily-$(date +\%F).sql.gz
```

---

## 7. 使用边界（重要）

本系统设计为**单管理员、自托管**：

- ✅ 管理**你自己**的账号
- ✅ 自己电脑、自己的服务器上跑
- ❌ **不要**开放注册给他人使用
- ❌ **不要**把别人的学号密码收集进来代签
- ❌ 不含任何验证码绕过、风控绕过、批量滥用逻辑

原因很实际：服务端会校验**账号↔设备绑定**，多人共用一台服务器、IP 与设备指纹雷同，很容易被判定异常并触发封禁 —— 到时代签的人一起受影响。而且集中保管他人密码本身就是风险。

---

## 8. 故障排查

| 现象 | 排查 |
|---|---|
| `curl /health` 返回 `degraded` | `docker compose logs postgres`，确认数据库起来了 |
| 页面能开但接口 502 | `docker compose logs api`；确认 `api` 已 healthy |
| 登录后立刻被踢回登录页 | 检查 `SITE_ADDRESS` 与访问域名是否一致（Cookie 域不同会丢） |
| 任务一直 `pending` | Worker 没在跑：`docker compose logs worker`；顶栏 Worker 灯应为绿 |
| 任务超时 | 调大 `.env` 里默认超时，或建任务时单独指定 |
| Caddy 签不下证书 | 确认 80 端口放通、DNS 已生效；`docker compose logs caddy` |
| 凭据无法解密 | `CREDENTIAL_KEY` 被改过。用原密钥恢复，或重新录入账号 |

---

## 9. 本地开发

```bash
# 后端
cd web/backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql+asyncpg://cpdaily:cpdaily@localhost:5432/cpdaily
export REDIS_URL=redis://localhost:6379/0
export SECRET_KEY=dev
export BOOTSTRAP_ADMIN_PASSWORD=devpass
uvicorn app.main:app --reload
# 另开一个终端跑 Worker
python -m app.runner.worker

# 前端
cd web/frontend
npm install
npm run dev          # http://localhost:5173，已配好 /api 代理
```

---

## 10. 验收命令

```bash
npm run lint
npm run test
npm run build
pytest backend/tests -q
docker compose config
docker compose up -d --build
curl -fsS http://localhost/health
```
