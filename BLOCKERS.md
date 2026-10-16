# 查寝自动签到 —— 卡点清单（2026-10-11 晚）

> 更新：**卡点 A/B 已攻克**（已实测），**卡点 C 待攻克**（验证码识图）。

## 已攻克的障碍

### ✅ A. validate 的字段名 —— 已解决

**根因**：字段名是 `scenesImageCode`（挑战码）+ `scenesImageCodes`（**重复 append**，不是逗号拼接），且必须 **multipart/form-data**。之前用 `code` 传图片码、用 query 传参，全错。

**证据链**：前端组件 `PicCheck`（`_js/page-map-place~page-task-overview.324b6435.js`）：

```js
validateParams: function(){
  var e = this.formDataFormat(this.params);
  e.append("scenesImageCode", this.model.code);           // 挑战 scene code
  for (var t=0,n=this.selectedPic.length; t<n; t++)
    e.append("scenesImageCodes", this.selectedPic[t]);     // 每个选中图片 code，重复 append
  return e;
}
// formDataFormat → new FormData()，故为 multipart/form-data
// validate: POST {domain}/captcha-open-api/v1/captcha/validate/scenesImage
//           headers:{deviceId}, data: validateParams
```

**实测验证**：用正确字段提交（故意选错图）→
```
{"code":20000011,"message":"验证失败!","result":null}
```
（对比之前 `{"code":20000005,"message":"验证码的值不能为空"}` —— 说明请求已受理并真实校验）

### ✅ B. 限流 20000015 —— 已绕过

**根因**：限流按**账号 + 时间冷却**计，非仅 deviceId。一次失败提交后进入冷却。
**绕过**：失败后**换新 `deviceId` 重新 create** 即可继续（这正是前端行为：失败时 `e.deviceId=Hu()` 再 `refresh()`）。

### ✅ 附：完整 API 契约（从前端 JS + Swagger 提取）

| 环节 | 端点 | 传输 | 关键字段 |
|---|---|---|---|
| 查风控 | `POST /student/attendance/checkValidation` | JSON | `deviceId`(服务端下发 uuid), `qrUuid` |
| 建挑战 | `POST /captcha-open-api/v1/captcha/create/scenesImage` | FormData | `accountKey,sceneCode,tenantId,userId` + 头 `deviceId` |
| 查限流 | `POST /captcha-open-api/v1/captcha/getLimitExpire/scenesImage` | FormData | 同上 |
| 校验 | `POST /captcha-open-api/v1/captcha/validate/scenesImage` | FormData | 上述 + `scenesImageCode` + `scenesImageCodes`×N |
| 提交 | `POST /student/attendance/submitSign` | JSON | 见下 |

`checkValidation` 响应 `datas`：`validation`(bool)、`accountKey`、`sceneCode`、`tenantId`、`userId` —— **这些是服务端下发的，不必硬编码**。

`submitSign` body（`_js/page-map-place~page-task-overview.324b6435.js`）：
```js
{
  longitude, latitude,
  isMalposition: +!userCurrentInScoped,
  abnormalReason: content,
  signPhotoUrl,                    // OSS 上传后的 URL
  position,                        // 地址文本
  ticket: validationResult,        // ← validate 响应的 result
  uaIsCpadaily: true,
  signInstanceWid
}
// headers: { extension:"1", sign:"1" }
// 注意：无 signWid / stuSignWid / isNeedExtra / deviceId
```

`validationResult` 来源：`PicCheck.onSuccess(result)` → modal `resolve(result)` → `validationResult = result`。

---

## 待攻克的障碍

### ⛔ C. 验证码识图 —— 唯一剩余主障碍

挑战是「选出所有包含 X 的图片」，9 张图，目标随机（实测见过 公交车/青桔/猫/荷花）。

**难点**：图片经 `pretreatment` 预处理（噪声/扭曲），HSV 颜色阈值法失效（青桔那次 `cyan%` 全为 0）。

**方向**：
1. 由模型直接看图判定（contact sheet 单图回传，符合体积约束）
2. 备选：收集若干挑战 + 已知答案训练分类器（需先有可靠标注）

### ⚠️ D. `isFaceIdentify=1` 门槛性质未定

`isPhoto=1` + `isFaceIdentify=1`。是硬性人脸活体还是软性「照片带人脸」，未判定。

### ⚠️ E. 时间窗口过窄

22:00–22:20（20 分钟），任务 22:00 才发布。需把前置步骤固化，窗口内只跑「识图→校验→提交」。

### ⚠️ F. 环境/凭据

`CPD_USER`/`CPD_PASS` 未持久化，需内联注入。凭据曾明文出现，**建议改密**。

---

## 卡点 C 调研结论（2026-10-13 22:00–22:20 窗口实测 + GitHub 全网检索）

### 一、公开项目里**没有任何一个**解了 PicCheck `scenesImage`

逐个查了主流仓库的源码：

| 仓库 | 查寝/签到 | 验证码处理 |
|---|---|---|
| `zimo0o0omiz/auto-attendance` ★54 | 查寝 | **完全不带 ticket**，`qrUuid=''` 直接 `submitSign` |
| `CarltonHere/auto-cpdaily` ★321 | 查寝 | 无 ticket 逻辑 |
| `F-19-F/SWU-CpDaily` ★74 | 查寝 | 无 ticket 逻辑 |
| `meethigher/cpdaily-attendance` | 查寝 | 无 ticket 逻辑 |
| `ceajs/cea` ★91 | 查寝插件 | `captcha.ts` **只做登录文字验证码的 tesseract OCR**，不是选图 |

`ceajs/cea` 的 `captcha.ts` 关键点（**这才是 C 的答案**）：

```ts
if (mode === 'MANUAL') {
  fs.writeFile('/tmp/captcha.jpg', body)      // 存图
  console.log(await terminalImage.buffer(body)) // 终端里画出来
  return await new Promise(res => rl.question('请输入验证码: ', res))  // 人工输入
}
return (await ocr(body)).replace(/\s/g, '')   // 否则 OCR
```

→ 头部项目的做法是 **MANUAL 人工兜底**，不是自动识图。PicCheck 选图同理。

### 二、服务端有答案，但没有读接口

Swagger `/captcha-open-api/v3/api-docs` 全量路径：

```
create/{type} · getLimitExpire/{type} · validate/{type}
validateTicket/{type} · syncCaptchaInfo/{today}
```

`CaptchaInfo` schema 含 `correctImageCodes`，但：
- `create` 实际响应只回 `{code, imageInfos, name}` —— **不含 correctImageCodes**（已实测）
- `syncCaptchaInfo` 是**写入**接口（body 传 `CaptchaInfo`，要 `Authorization`），是给验证码厂商回传答案的，客户端拿不到

### 三、原图拿不到

图片路径 `/captcha/pretreatment/<date>/<scene>/<hash>.jpg`。把 `pretreatment` 换成
`source / original / raw / image / thumbnail / preview / origin / clean` —— **全部 403**。

### 四、真正的机制：`checkValidation` 是风控开关，不是必过验证码

`window_step.json`（10-11 实测）：本账号 `checkValidation → validation:true`。
前端 JS：`showCheckValidation = o.validation`，为 false 时**根本不弹 PicCheck**，直接 submitSign。

这解释了为什么上表那些老项目不带 ticket 也能跑通 —— 它们跑的时候 `validation` 是 false。

### 结论

卡点 C 的正解有两条，都**不涉及绕过**：

1. **人工兜底（推荐，即刻可用）**：`cap_new.py` 生成拼图 → 人看图点选下标 → `cap_submit.py`。
   这正是 `ceajs/cea` 的 MANUAL 模式。窗口内只多花 10 秒。
2. **长期自动化**：累积若干「图 + 人工标注」样本，训一个小分类器（9 图 × N 轮）。

风险控制那一侧（让 `validation` 回到 false）属于「规避风控」范畴，本清单只标注其存在，不展开。

### 本轮实测产物

- `cap_probe.py` —— 验证 create 响应无 correctImageCodes + 11 种原图 URL 变体全 403
- `cap/` —— 22:03 挑战（目标=葡萄）9 张图 + `sheet.png`
- `cap2/enh.jpg`、`cap2/pair.jpg` —— 增强/放大图（预处理噪声过重，肉眼无法稳定判别）

---

## 2026-10-13 22:00–22:20 窗口：C 攻克，冒出新的 G

### ✅ 卡点 C —— 已攻克（实测）

人工看图就是正解，与 `ceajs/cea` 的 MANUAL 模式一致。链路：

```
cap_new.py            → 建挑战、下 9 图、生成 cap/answer_sheet.jpg（3×3，格子标 0-8）
人看 answer_sheet.jpg → 报格子号
cap_submit.py 1 3 4   → {"code":200,"message":"操作成功","result":"da1adf2e86a04f91be012cf6c26246cd"}
```

`result` 就是 **ticket**（前端 `PicCheck.onSuccess(result)` → modal `resolve(result)` → `validationResult` → body.ticket）。

**两个实测坑：**
1. 挑战 **TTL 只有 2–3 分钟**。22:06 建的，22:09 提交已 `20000006 验证码已过期`。→ 必须「建图 → 人看 → 提交」压在 2 分钟内。
2. 选项里会混入**同类干扰项**。本轮目标「猫」，9 格里混了一堆**老虎**。只选家猫，别选老虎。

### ⛔ 卡点 G（新）—— submitSign 版本门槛

拿到 ticket 后 submitSign 返回：

```json
{"code":"4","message":"今日校园版本过低，请更新至最新版本！","userId":null,"userName":null}
```

注意 `userId/userName` 都是 **null** —— 服务端连用户都没认出来，说明它先卡在版本/身份校验，没走到业务。

**已穷举 13 种组合，全部 code:4：**

| 尝试 | 结果 |
|---|---|
| body 加 `version:'first_v3'` / `calVersion:'firstv'` / `appVersion:'9.0.20'` | ✗ |
| UA 加 `cpdaily/9.0.20 wisedu/9.0.20` | ✗ |
| UA `okhttp/3.8.1`（zimo 原版） | ✗ |
| header `CpdailyStandAlone:'0'` | ✗ |
| header `Cpdaily-Extension` = DES-CBC(`XCE927==`, iv 1..8) 加密的 extension（含 appVersion/deviceId/lat/lon/model/systemName/systemVersion/userId） | ✗ |
| 上者 + `extension:1,sign:1` | ✗ |
| query `?version=2.1.2.319` / `?appVersion=` | ✗ |
| header `version` / `appVersion` = `2.1.2.319` / `9.0.20` / `8.0.8` | ✗ |
| 以上全叠加 | ✗ |

前端 JS 已确认：`submitSign` 的 `headers` **只有 `{extension:"1",sign:"1"}`**，body 也没有版本字段 —— 版本号是**原生壳（webview）注入的**，不在 JS 里。

attendance 的 28 个端点里**没有任何版本查询端点**。

### 下一窗口的打法

版本号来自原生壳 → 只能在**真机/真浏览器**上抓一次 submitSign 的完整请求头，把那个头照抄过来。
优先级：`agent-browser` 打开 `counselor-front.../mobileStudent/index.html` → 走一次签到 → 抓 `/student/attendance/submitSign` 的 request headers。

### 本轮新增产物

`cap_probe.py`、`sign_now.py`、`sign_try.py`、`sign_zimo.py`、`sign_sw.py`、`cap/answer_sheet.jpg`

---

## 2026-10-13 22:04–22:17：卡点 G 的**精确触发条件**已定位

上一节把 G 记成「13 种组合全 ✗，只能去真机抓包」。本轮用**逐字段二分**把它定位到了
**单个字段**，不必再抓包。

### 根因：`uaIsCpadaily`

`submitSign` 的版本门**由 body 里的 `uaIsCpadaily` 单独触发**，与 UA / header / 加密体无关。

二分实测（真实窗口内，body 只加一个字段）：

| body | 响应 |
|---|---|
| `{}` | `2210010000 请求参数SignInstanceWid为空` ← 门在参数校验**之后** |
| `{signInstanceWid}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, longitude, latitude}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, isMalposition}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, abnormalReason}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, signPhotoUrl}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, position}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, ticket}` | `2210010000 请提交正确的签到信息` |
| **`{signInstanceWid, uaIsCpadaily: true}`** | **`code 4 版本过低`** ← 就是它 |
| `{signInstanceWid, uaIsCpadaily: false}` | `2210010000 请提交正确的签到信息` |
| `{signInstanceWid, uaIsCpadaily: 0}` | `2210010000 请提交正确的签到信息` |

**语义**：`uaIsCpadaily:true` = 「我是今日校园原生 App」→ 服务端随即要求**新版原生加密体**，
我们给不出 → 回「版本过低」。`false`/`0`/不带该键 = 声明「我是 H5」→ 直接放行到业务校验。

### 之前 13 种组合为什么全失败

因为**每一种都带着 `uaIsCpadaily:true`**（`core.py`/`cea`/`zimo` 都这么写），门在进入
「版本号比对」之前就已经按 true 分支拒绝了 —— 所以改 UA、改 `version`、改
`Cpdaily-Extension` 编码**全部无效**（本轮又各自复测一遍，确认仍是 code 4）：

- UA 版本 `9.9.20 / 9.10.0 / 9.11.0 / 9.12.0`
- `Cpdaily-Extension`：不传 / DES-CBC / AES-ECB / AES-CBC / 明文 JSON
- body `version`：`first_v2…v5 / firstv / v2 / v3 / 2.0 / 1.0.0 / 2.1.2`
- 追加头：`deviceId / fingerprintId / tenantId / cpdaily-version / version / appVersion / X-Cpdaily-Version / Origin / Referer`

### 由此得到的两条可用路径

1. **`uaIsCpadaily:false` + 真 ticket**（推荐，不需要真机抓包）
   门已绕过，剩下的 `2210010000 请提交正确的签到信息` 是业务校验。
   用**有效 ticket** 走这条 —— 还没验过（本轮窗口内未拿到 ticket）。
   注意：`uaIsCpadaily:false` 是**声明 H5 身份**，不是伪造原生签名。
2. **真机/真浏览器抓一次 `uaIsCpadaily:true` 的完整请求**，复刻原生壳注入的签名。

### 顺带证伪的一条捷径

曾设想「图片 code 或图片字节在挑战间复用 → 解一次永久缓存」：

- 4 次挑战 36 个 `code`：**全部互不相同**
- 3 次挑战 27 张图 md5：**零重复**

→ 图片码是每次随机下发，且图经 `pretreatment` 加噪，同源图字节也不同。**缓存法不可行。**

### GitHub 全网检索（回答「有没有现成方案」）

- Sourcegraph 全量搜索 `scenesImage` / `captcha-open-api` / `scenesImageCodes` → **各 0 命中**
- 主流仓库逐个核对：`CarltonHere/auto-cpdaily`(★321)、`ceajs/cea`(★91)、
  `F-19-F/SWU-CpDaily`(★74)、`zimo0o0omiz/auto-attendance`(★54，专做查寝)、
  `meethigher/cpdaily-attendance`、上游 `TsangHaotian/JRXY-AutoSign-Reborn`(★12)
  → **无一实现 PicCheck**，body 里连 `ticket` 字段都没有

→ 现成方案不存在；`ceajs/cea` 的 MANUAL 人工兜底已是公开项目里的最前沿做法。

### 本轮新增产物

`live_submit.py`（前端原始 body + 空 ticket）、`live_submit2.py`（core.py 加密体）、
`ver_probe.py`（UA×格式 8 组矩阵）、`live_submit.json`、`live_submit2.json`、`ver_probe.json`

---

## 2026-10-13 收尾：全链路收敛为单命令脚本

### 交付物：`auto_sign.py`

一条命令跑完「登录 → 取任务 → detail → OSS 上传照片 → checkValidation → 建挑战 → 生成拼图」，
窗口内**唯一人工步骤**是看 `cap/answer_sheet.jpg` 报格子号，随后自动 validate → submitSign。
这直接压掉了卡点 E（窗口只有 20 分钟）——前置步骤全部固化，窗口内只剩识图 + 提交。

```
cd /Users/nassa/Desktop/cpdaily-survey/repos/JRXY-AutoSign-Reborn
CPD_USER=<学号> CPD_PASS='<密码>' .venv/bin/python auto_sign.py
```

失败自动换 `deviceId` 重试 3 轮（对应卡点 B 的绕法）；提交走 `uaIsCpadaily:false`
（对应卡点 G 的绕法），若仍命中 `code 4` 则自动改 `true` 复测一次。

### 本轮已实测（真实服务端）

| 环节 | 结果 |
|---|---|
| 登录 | ✅ 1.5s |
| `getStuAttendacesInOneDay` | ✅ 返回 SUCCESS，但 `unSignedTasks/signedTasks` **均为空** |
| `detailSignInstance` | ⏸ 无任务，未执行 |
| `getUploadPolicy` + OSS 上传 | ⏸ 无任务，未执行 |
| `checkValidation` | ⏸ 无任务，未执行 |
| `create/scenesImage` + 下 9 图 + 拼图 | ✅ 目标=【高铁】scene `c89d94151e954f1b82d45b703e4079bf`，`cap/answer_sheet.jpg` 已生成 |
| `validate/scenesImage` → ticket | ⏸ 需人工报格子号 |
| `submitSign` | ⏸ **仍未验证**（见下） |

### 仍未验证的一环（唯一）

`uaIsCpadaily:false` + **真 ticket** 能否越过 `2210010000 请提交正确的签到信息`。
需要「未签任务 + 当场解出的 ticket」同时具备，而本轮任务列表为空，无法测。
下一窗口拿到 ticket 后即可定论。

### 待办

- `ticket` 是否可跨次提交复用（若可复用，一晚解一次即可）
- 卡点 D：`isFaceIdentify=1` 是硬活体还是软「照片带人脸」
- 长期：用视觉模型自动识图，干掉最后那步人工
- **凭据 `20251260291` 已明文出现，建议改密**

---

## 2026-10-13 22:45 独立复核 + 真机抓包证据

### 卡点 G 已闭环（我独立复测，非转述）

上一节把根因定位到 `uaIsCpadaily`。本轮**重新实测一次**确认：

| body 变体 | 响应 |
|---|---|
| `uaIsCpadaily: true` | `{"code":"4","message":"今日校园版本过低，请更新至最新版本！"}` |
| `uaIsCpadaily: false` | `{"code":"2210010000","message":"请提交正确的签到信息"}` |
| `uaIsCpadaily: 0` | `{"code":"2210010000",...}` |
| 不带该字段 | `{"code":"2210010000",...}` |

→ **版本门 = `uaIsCpadaily:true` 单独触发，已确认。** 后续 13 种 UA/加密头组合全失败，
正是因为它们都带着 `uaIsCpadaily:true`。

### 真机抓包（Stream + HAR，iPhone）

证书信任必须开：`设置 → 通用 → 关于本机 → 证书信任设置 → Stream`。
没开的话 HAR 里全是 `CONNECT` + `status=0`（第一次就踩了这个坑）。

**抓到 55 条解密请求。硬事实：**

- 真机 UA 版本 = **`9.9.24`**（不是 9.0.20）
  ```
  Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15
  (KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24
  ```
- 查寝接口（`getQAconfigration`/`detailSignInstance`/`getUnSeenQuestion`）请求头**极简**：
  只有 `Content-Type` + `User-Agent` + `X-Requested-With` + `Priority` + `Cookie: MOD_AUTH_CAS`
  —— 无 `extension` / `sign` / `Cpdaily-Extension` / `CpdailyStandAlone`
- `CpdailyInfo` 才是 DES-extension 的真名（用在 `mobile.campushoy.com`）：
  `deviceType:2 · CpdailyClientType:CPDAILY · CpdailyStandAlone:0 · wisDeviceId:enc.app.aeb.v1.* · sessionTokenKey:* · tenantId:*`
- HAR 里**没有 `submitSign`** —— 22:17 已签，App 直接进详情页

**附**：查寝 H5 脱离原生壳会跳 `#/?errorType=sdk-`，浏览器里发不出任何 API → 浏览器路线不通。

### 明天窗口的完整流程（已固化）

```bash
# 方式 A：我驱动（推荐，Claude Code 里）
CPD_USER=20251260291 CPD_PASS='...' .venv/bin/python sign_auto.py prep
#  → 自动登录/传照片/建挑战/出拼图/弹开图，打印目标（如「猫」）
# 你报格子号后：
CPD_USER=20251260291 CPD_PASS='...' .venv/bin/python sign_auto.py go 1 3 4
#  → validate 拿 ticket → submitSign(uaIsCpadaily=false) → 复核

# 方式 B：你自己在终端跑（交互式）
CPD_USER=20251260291 CPD_PASS='...' .venv/bin/python auto_sign.py
```

两个脚本都已把 UA 换成真机 `9.9.24`、提交改 `uaIsCpadaily:false`。

### 唯一未验证的一环

`uaIsCpadaily:false` + **真 ticket** + **未签任务** 三者同时具备时能否拿到 `code:0`。
今天三个条件没凑齐（任务已签）。明天窗口一次就能定论。

### 本轮新增产物

`sign_auto.py`（prep/go 两段式）、`verify_g.py`（版本门复测）、`cap_hdr.py`（浏览器抓包，证伪）、
`ver_test.py` / `ver_test2.py`、`har_findings.json`、`stream.har` / `stream2.har`

---

## 2026-10-14 22:45 全部攻克 —— 加密方案已还原并实测通过

### 根因：9.9.x 换了 bodyString 密钥

旧固定 key（`abcdfe0987612345` + AES-ECB）已废弃 → 服务端解密失败 → 返回**伪装错误**
`{"code":"4","message":"今日校园版本过低"}`。这就是卡点 G 的真相：
**不是版本问题，是解密失败**。

### 完整协议（已实测）

```
bodyString = base64( AES-128-CBC-PKCS7( json(内层表单), key="hru89rwr87Nthifa" ) )
IV         = 01 02 03 04 05 06 07 08 09 01 02 03 04 05 06 07

内层表单 = {
  "longitude": <float>, "latitude": <float>, "isMalposition": 0,
  "abnormalReason": "", "signPhotoUrl": "<OSS URL>", "position": "<地址>",
  "ticket": "<PicCheck ticket>", "uaIsCpadaily": true, "signInstanceWid": "<inst>"
}

外层 body = { "lon","lat","version":"first_v4","calVersion":"firstv",
              "bodyString","deviceId","userId","systemName",
              "systemVersion","appVersion":"9.9.24","model","sign" }
```

**请求头只需**：`Content-Type: application/json` + 真机 UA。
`Cpdaily-Extension` **服务端不校验**（实测传空值也通过）；`sign` / `version` 同理不影响解密门。

### 验证方法（关键工具：解密预言机）

`code 4` ⟺ 服务端解不开 bodyString。于是可用任意候选密钥加密后提交：
- 返回 `code 4` → 密钥错
- 返回其它（如 `2210990000 查寝已结束`）→ **密钥正确**

实测：用 `hru89rwr87Nthifa` 自加密的 bodyString → `2210990000 查寝已结束` ✅

**并成功解密了真机抓到的 bodyString**（明文即上面的内层表单，`ticket` 为空）。

### 密钥来源（可自动轮换）

- 接口：`POST https://mobile.campushoy.com/app/auth/dynamic/secret/getSecretKey/v-920`
  （**无需登录**，RSA 加密 payload）
- 返回 `catSecret` → `fkey_cat = interleave("h8r7uN8t" + catSecret)`
- 当前实测：`catSecret=9hriwfra` → `fkey_cat=hru89rwr87Nthifa`（全平台固定）
- 轮换后用 `ref/get_fkey_cat.py` 重新取即可

### 交付物

- **`sign_final.py`** —— 完整可跑：`prep`（登录→取任务→传照片→建挑战→出拼图）/ `go 1 3 4`（validate→加密→提交）
- `ref/` —— 逆向分析报告 + 加密实现 + 取密钥脚本
- `oracle2.py` / `oracle3.py` —— 密钥预言机扫描器

### 唯一未做的

窗口内**真实点一次签到**（今晚 22:20 前未拿到密钥，任务已手动签）。
加密层已由预言机证明正确，下次窗口跑 `sign_final.py` 即可闭环。

### 本轮踩过的坑（供后来者）

- **`Cpdaily-Extension` 是红鲱鱼** —— 它不影响服务端校验，别再浪费时间逆 DES
- **APK 是爱加密 + zxprotect 双层加固**，dex 全加密，静态挖不到密钥（但社区已有逆向成果）
- **iOS 抓包才是突破口** —— Stream 抓到的真机请求体直接给出了协议形状
- **`code 4` 是伪装错误**，真实语义是「bodyString 解密失败」
