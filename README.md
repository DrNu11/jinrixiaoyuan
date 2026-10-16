# 今日校园查寝签到工具

基于 [ZimoLoveShuang/auto-sign](https://github.com/ZimoLoveShuang/auto-sign) 改造的今日校园查寝签到工具。  
重新设计了架构：`core.py` 共享业务逻辑，`app.py` 桌面版，`main.py` 命令行版。

## 声明

本项目仅供学习交流，如作他用所承受的任何直接、间接法律责任一概与作者无关。

## 功能

- 扫码登录（CAS认证），**会话持久化**（一次扫码，7天内免登录）
- 查看今日查寝任务
- 模拟手机APP签到（DES+AES加密，真实UA，固定校区定位）
- 多校区支持
- 桌面版 + 命令行版 双入口

## 适配学校

- **新疆师范大学** — 昆仑校区 / 温泉校区

## 使用方法

### 安装依赖

```bash
pip install -r requirements.txt
```

### 桌面版

```bash
python app.py
```

1. 选择校区 → 点击扫码登录 → 今日校园APP扫描二维码
2. 自动显示查寝任务
3. 选照片（如需）→ 选中任务 → 签到

### 命令行版

```bash
# 首次需要扫码登录
python main.py login

# 列出任务
python main.py list

# 签到（按序号或名称）
python main.py sign                    # 默认签第一个未签
python main.py sign --index 0          # 签第1个
python main.py sign --name "晚间"      # 按名称匹配
python main.py sign --photo a.jpg      # 带照片签到

# 静默模式（使用已保存会话，适合云端/定时任务）
python main.py --headless list
python main.py --headless sign --index 0 --photo a.jpg

# 查看登录状态
python main.py status
```

## 项目结构

```
├── sign_final.py   # 现役签到脚本（本轮实测通过）
├── cpdaily.py      # 登录与会话模块
├── core.py         # 业务核心（原作者实现，保留）
├── app.py          # tkinter 桌面版
├── main.py         # 命令行版
├── BLOCKERS.md     # 完整踩坑记录（含密钥定位过程）
├── ref/            # 逆向分析报告 + 密钥工具
├── web/            # Web 控制台（FastAPI + React）
│   ├── ARCHITECTURE.md
│   ├── README-deployment.md
│   └── ACCEPTANCE.md
├── config.yml      # 配置（学校、校区、密钥）
├── .session_cookies.json  # 登录会话文件（自动生成）
└── requirements.txt
```

## ✅ 已知问题已解决 —— "版本过低" 的真相

> 本节原为「急寻英雄好汉」，现更新为实际解法。**问题已修复，签到可正常跑通。**

### 症状（已解决）

签到时报错：**"今日校园版本过低，请更新至最新版本！"**

### 真相：这不是版本问题，是解密失败

服务端返回的这句话是**伪装错误**。它的真实含义是：

> **「我用当前密钥解不开你的 `bodyString`。」**

服务端认为解不开 = 你用的是旧客户端 = 谎称"版本过低"。所以改 UA、改版本号、改请求头**全都没用** —— 门不在那儿。

### 新密钥

9.9.x 起签到请求体改用下面这套（旧的 `abcdfe0987612345` + AES-ECB 已废弃）：

```python
bodyString = base64( AES-128-CBC-PKCS7( json(内层表单), key="hru89rwr87Nthifa" ) )
IV         = 01 02 03 04 05 06 07 08 09 01 02 03 04 05 06 07
外层 version=first_v4   calVersion=firstv
```

| 用途 | 算法 | 密钥 | IV |
|---|---|---|---|
| 请求体 `bodyString` | AES-128-CBC / PKCS7 | `hru89rwr87Nthifa` | `01..09 01..07` |
| 请求头 `Cpdaily-Extension` | DES-CBC / PKCS5 | `XCE927==` | `01..08` |

**注意**：`Cpdaily-Extension` 头服务端**并不校验**（实测传空值也照样通过）。别在这上面浪费时间。

### 密钥可自动轮换

密钥是全平台固定值，但服务端留了轮换接口。变了就重新取：

```
POST https://mobile.campushoy.com/app/auth/dynamic/secret/getSecretKey/v-920   （无需登录）
返回 catSecret → fkey_cat = interleave("h8r7uN8t" + catSecret)
```

实测：`catSecret=9hriwfra` → `fkey_cat=hru89rwr87Nthifa`

### 排查方法：解密预言机

这是定位密钥时最好用的技巧 ——

| 响应 | 含义 |
|---|---|
| `code 4 版本过低` | **服务端解不开 bodyString** |
| 其它（如 `2210990000 查寝已结束`） | 解密成功，只是卡在业务校验 |

所以拿候选密钥加密后提交，**只要不是 `code 4`，密钥就是对的**。当时就是用这个方法在 22 组候选里逐个试出来的。

> ⚠️ 注意：空响应不能当成功。曾因把空响应误判为"命中"而白高兴一场 —— 判定前先确认响应非空。

### 补充：APK 挖不出密钥

今日校园 APK（`com.wisedu.cpdaily`）有**爱加密 + zxprotect 双层加固**，`classes.dex` 只有 13KB，真代码在 `assets/ijiami.dat`（19.6MB）里且全加密，静态搜不到任何密钥。这条路要动态脱壳，成本很高 —— 上面那套密钥是从社区已有的逆向成果里拿到的。

**真正省事的突破口是抓包**：用 Stream（iOS）抓一次真机的 `submitSign`，请求体形状就全暴露了。注意 iOS 上证书要**装两次**才生效（`设置 → 通用 → 关于本机 → 证书信任设置` 打开完全信任），否则 HAR 里全是 `CONNECT` + `status=0`。

### 本来想干嘛（进展）

1. ✅ 修复版本检测问题，让签到能正常跑
2. ✅ 网页端管理后台（查看签到记录、手动触发、实时日志）
3. ⬜ 部署到服务器定时自动签到
4. ⬜ 推送通知
5. ⬜ 多用户

## 技术说明

| 项目 | 说明 |
|------|------|
| 加密方式 | AES-128-CBC（bodyString）+ DES-CBC（Cpdaily-Extension）+ MD5 签名 |
| APP版本 | cpdaily/wisedu 9.9.24 |
| 定位方式 | 固定经纬度（无需 GPS），位置字符串可配置 |
| 会话有效期 | 7天 |
| 当前密钥状态 | ✅ 有效 — `hru89rwr87Nthifa`（可经 `getSecretKey` 接口轮换后重取） |
| 验证码 | 按需触发。`checkValidation.validation == false` 时不需要 |

## 项目演化史

### 项目起源
本项目源自 [ZimoLoveShuang/auto-sign](https://github.com/ZimoLoveShuang/auto-sign)（GitHub 上一个通用的今日校园签到框架），经 [CarltonHere/auto-cpdaily](https://github.com/CarltonHere/auto-cpdaily) 继续维护后，被我拉过来针对新疆师范大学做定制。

老项目是一个纯命令行工具，支持签到、信息收集、工作日志等多种任务类型，依赖 YAML 配置驱动，适合服务器定时任务场景。

### 我接手后干了什么

**删掉的：**
- 整个 `actions/` 模块（CAS 登录、IAP 登录、信息收集、工作日志、多端推送）——老项目功能太多太杂，我只关心查寝签到
- 旧的入口文件 `index.py` 和一堆推送模块

**新增的：**
- `app.py` — 完整的 tkinter 桌面版 GUI
- `core.py` — 把查寝签到的业务逻辑抽成独立模块，GUI 和 CLI 共用
- `main.py` — 保留命令行入口，支持静默签到（适合定时任务）

**改的：**
- 配置大幅精简，只保留新疆师范大学
- 坐标从固定值改成随机微偏（模拟真实定位浮动）
- 设备 ID 持久化（同一账号固定设备，不再每次生成新的）
- 签到流程加入随机延迟（模拟人类操作节奏）
- UI 来回折腾了几轮（tkinter → PyQt5 → PySide6 → 最终回到 tkinter）

### 和老项目比，核心差异

| 方面 | 老项目 | 现在 |
|------|--------|------|
| 定位 | 通用签到框架，适配多学校多任务 | 专攻新师大查寝签到 |
| 交互 | 纯命令行 | GUI 桌面版为主，CLI 为辅 |
| 代码结构 | 功能分散在 actions/ 多个文件 | 逻辑集中 core.py + app.py |
| 依赖 | 有腾讯云 OCR、多个推送 SDK | 只保留核心加密和网络库 |
| 签到方式 | 定时脚本 | 手动点按钮，也可命令行静默跑 |

### 当前进度

**已实现的：**
- ✅ CAS 扫码登录 + 会话持久化（7天免登录）
- ✅ 查寝任务列表拉取和展示
- ✅ 查寝签到提交（带照片上传）
- ✅ 完整模拟手机标头（UA、Cpdaily 协议头、加密 extension）
- ✅ 人类行为模拟（随机延迟、坐标微偏、固定设备 ID）
- ✅ 桌面版 GUI + 命令行双入口
- ✅ 切换账号

**加密层（本轮攻克）：**
- ✅ 定位到"版本过低"实为解密失败的伪装错误
- ✅ 拿到新密钥 `hru89rwr87Nthifa`（AES-128-CBC），签到实测通过
- ✅ 确证 `Cpdaily-Extension` 头服务端不校验
- ✅ 确证验证码按需触发，多数情况不需要

**Web 控制台（`web/`）：**
- ✅ FastAPI + React 全栈，独立 Worker 执行任务
- ✅ 实时日志（SSE）、任务历史、账号配置、系统设置
- ✅ 凭据 AES-GCM 加密入库，日志与响应统一脱敏
- ✅ Docker Compose + Caddy 一键部署，含部署文档与验收记录

**待办：**
- ⬜ 服务器定时自动签到（目前需手动触发）
- ⬜ 签到结果推送通知
- ⬜ 人脸识别结果回查（`isFaceIdentify=1` 时进队列，`signStatus` 稍后才变 4）

### 现役脚本

| 文件 | 说明 |
|---|---|
| `sign_final.py` | **当前可用的签到脚本**（本轮实测通过） |
| `cpdaily.py` | 登录与会话模块 |
| `core.py` / `main.py` / `app.py` | 原作者的实现，保留未改动 |

```bash
# 直接跑
CPD_USER=<学号> CPD_PASS='<密码>' .venv/bin/python sign_final.py

# 位置可覆盖（默认取服务端围栏列表）
CPD_POSITION='山东省菏泽市牡丹区国花大道' \
CPD_LON=115.4857593387725 CPD_LAT=35.286599995552024 \
CPD_USER=<学号> CPD_PASS='<密码>' .venv/bin/python sign_final.py
```

```bash
# Web 控制台
cd web && docker compose up -d --build
```

详见 `web/ARCHITECTURE.md`、`web/README-deployment.md`、`web/ACCEPTANCE.md`。

## 许可证

MPL-2.0
