"""登录 → 票据交换 → 打业务 API，把真实响应原样打出来。

依据（已由现有可用项目证实，非推测）：
  DecoAri/JavaScript  Loon/campusphere.js
  该脚本用「Cookie + 纯 JSON + uaIsCpadaily:false」调 wec-counselor-sign-apps，
  全程无 Cpdaily-Extension / bodyString / sign —— 即 H5 通道。

  本探针按该已证实格式，依次打三个接口：
    1. stu/sign/getStuSignInfosInOneDay   列任务
    2. stu/sign/detailSignInstance        任务详情（拿 extraFieldItems）
    3. stu/sign/submitSign                提交（本探针只试，不真的签）

  同时也打 JRXY 用的 wec-counselor-attendance-apps 作对照。

用法:
    CPD_USER=学号 CPD_PASS=密码 [CPD_CAPTCHA=验证码] python probe_business.py
    CPD_SUBMIT=1   # 加此项才会真的提交签到（默认只读）
"""
import json
import os
import sys

import requests

from iap_login import IAPLogin, NeedCaptcha

requests.packages.urllib3.disable_warnings()

CAMPUS = 'https://hezevc.campusphere.net'
ENTRY = CAMPUS + '/wec-portal-mobile/client/'

SIGN_BASE = CAMPUS + '/wec-counselor-sign-apps/stu/sign'
SIGN_ENTRY = CAMPUS + '/wec-counselor-sign-apps/stu/mobileStudent/index.html'
LIST_SIGN = SIGN_BASE + '/getStuSignInfosInOneDay'
DETAIL_SIGN = SIGN_BASE + '/detailSignInstance'
SUBMIT_SIGN = SIGN_BASE + '/submitSign'

ATT_BASE = CAMPUS + '/wec-counselor-attendance-apps/student/attendance'
LIST_ATT = ATT_BASE + '/getStuAttendacesInOneDay'

# Loon 脚本用的头（只有这三个 + Cookie）
H_H5 = {
    'Content-Type': 'application/json;charset=utf-8',
    'User-Agent': 'Mozilla/5.0 (Linux; Android 15; wv) MicroMessenger/8.0.47',
    'X-Requested-With': 'XMLHttpRequest',
}
H_APP = {
    'Content-Type': 'application/json;charset=utf-8',
    'User-Agent': ('Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Version/4.0 Chrome/120.0.0.0 Mobile Safari/537.36 '
                   'cpdaily/9.9.20 wisedu/9.9.20'),
}


def hr(t):
    print('\n' + '=' * 78)
    print(t)
    print('=' * 78)


def show(tag, r, n=1100):
    print(f'  [{tag}] HTTP {r.status_code}  CT={r.headers.get("Content-Type","")}  {len(r.content)}B')
    print(f'  body: {r.text[:n]}')


def main():
    user = os.environ.get('CPD_USER')
    pwd = os.environ.get('CPD_PASS')
    captcha = os.environ.get('CPD_CAPTCHA', '')
    do_submit = os.environ.get('CPD_SUBMIT') == '1'
    if not (user and pwd):
        print('用法: CPD_USER=... CPD_PASS=... [CPD_CAPTCHA=...] [CPD_SUBMIT=1] python probe_business.py')
        sys.exit(1)

    # ---------- 1. IAP 登录 ----------
    hr('1. IAP 登录')
    iap = IAPLogin()
    s = iap.session
    try:
        resp = iap.login(user, pwd, captcha)
    except NeedCaptcha:
        p = iap.fetch_captcha()
        print(f'  [!] 需要验证码，图已存: {os.path.abspath(p)}')
        print('  看字符后: CPD_CAPTCHA=xxxx 重跑'); sys.exit(2)

    try:
        j = resp.json()
    except Exception:
        print('  非 JSON:', resp.text[:400]); sys.exit(1)
    rc = j.get('resultCode')
    print(f'  resultCode = {rc}  →  {IAPLogin.explain(rc)}')

    if j.get('needCaptcha') or rc == 'CAPTCHA_NOTMATCH':
        p = iap.fetch_captcha()
        print(f'\n  [!] 服务端要求验证码，图已存: {os.path.abspath(p)}')
        print('  看字符后: CPD_CAPTCHA=xxxx 重跑'); sys.exit(2)
    if rc not in ('REDIRECT', 'SUCCESS'):
        print(f'\n  登录未通过: {json.dumps(j, ensure_ascii=False)[:500]}'); sys.exit(3)

    # ---------- 2. 票据交换 ----------
    hr('2. 票据交换（拿业务会话）')
    print(f'  登录后 cookies: {list(s.cookies.keys())}')
    if j.get('url'):
        print(f'  → GET {j["url"][:100]}')
        r = s.get(j['url'], verify=False, timeout=20, allow_redirects=True)
        print(f'    HTTP {r.status_code}  最终: {r.url[:100]}')

    for name, u in (('sign-apps 入口', SIGN_ENTRY), ('attendance 入口', ENTRY)):
        r = s.get(u, verify=False, timeout=20, allow_redirects=True, headers=H_H5)
        print(f'  → {name}: HTTP {r.status_code}  cookies={list(s.cookies.keys())}')
        r = s.get(u, verify=False, timeout=20, allow_redirects=True, headers=H_H5)
    print(f'  cookie 明细: ' + (', '.join(f'{c.name}(len={len(c.value)})' for c in s.cookies) or '(空)'))
    if not any(c.name == 'MOD_AUTH_CAS' for c in s.cookies):
        print('  [!] 未拿到 MOD_AUTH_CAS —— 后续大概率失败')

    CK = {c.name: c.value for c in s.cookies}

    # ---------- 3. 签到通道（Loon 已证实的格式）----------
    hr('3. wec-counselor-sign-apps —— Loon 脚本已证实的纯 JSON 通道')
    r = s.post(LIST_SIGN, headers=H_H5, data='{}', verify=False, timeout=20)
    show('H5/列任务', r)
    task = None
    try:
        d = r.json()
        datas = d.get('datas') or {}
        print(f'  code={d.get("code")!r} message={d.get("message")!r}')
        print(f'  datas 键: {list(datas.keys())[:15]}')
        if 'WEC-HASLOGIN' in datas:
            print(f'  >>> WEC-HASLOGIN = {datas["WEC-HASLOGIN"]!r}  ← 同一套 Web 会话体系')
        un = datas.get('unSignedTasks') or []
        lv = datas.get('leaveTasks') or []
        print(f'  未签任务 {len(un)} 条 / 请假 {len(lv)} 条')
        for t in un[:6]:
            print(f'    - {t.get("taskName")!r} | {t.get("singleTaskBeginTime")} ~ {t.get("singleTaskEndTime")}')
        if un:
            task = un[0]
    except Exception as e:
        print(f'  解析失败: {e}')

    # 若列任务成功，取详情并展示提交体
    if task:
        hr('4. 任务详情 + 构造提交体（只显示，不提交）')
        body = {'signWid': task.get('signWid'), 'signInstanceWid': task.get('signInstanceWid')}
        r2 = s.post(DETAIL_SIGN, headers=H_H5, data=json.dumps(body), verify=False, timeout=20)
        show('H5/详情', r2)
        extra = []
        try:
            dd = r2.json().get('datas') or {}
            for f in (dd.get('extraField') or []):
                for it in (f.get('extraFieldItems') or [])[:1]:
                    extra.append({'extraFieldItemWid': it.get('wid'),
                                  'extraFieldItemValue': it.get('content')})
            print(f'  extraField 项数: {len(extra)}')
            print(f'  定位相关字段: signPlaceSelected={dd.get("signPlaceSelected")!r}')
        except Exception as e:
            print(f'  详情解析失败: {e}')

        submit = {
            'abnormalReason': '',
            'position': '菏泽职业学院',
            'longitude': '115.4714868',
            'latitude': '35.2798878',
            'isNeedExtra': 1 if extra else 0,
            'isMalposition': 1,          # 1 = 范围外（Loon 脚本原文）
            'extraFieldItems': extra,
            'signPhotoUrl': '',
            'uaIsCpadaily': False,       # ← 关键
            'signInstanceWid': task.get('signInstanceWid'),
        }
        print('\n  将要提交的 body:')
        print('  ' + json.dumps(submit, ensure_ascii=False, indent=2))

        if do_submit:
            r3 = s.post(SUBMIT_SIGN, headers=H_H5, data=json.dumps(submit),
                        verify=False, timeout=20)
            show('H5/提交', r3)
        else:
            print('\n  （未提交。加 CPD_SUBMIT=1 才会真的签）')

    # ---------- 5. 对照：attendance 通道 ----------
    hr('5. 对照 —— wec-counselor-attendance-apps（JRXY 用的通道）')
    r = s.post(LIST_ATT, headers=H_H5, data='{}', verify=False, timeout=20)
    show('H5/attendance', r)
    r = s.post(LIST_ATT, headers=H_APP, data='{}', verify=False, timeout=20)
    show('原生/attendance', r)

    hr('6. 汇总')
    print(f'  最终 cookies: {list(s.cookies.keys())}')
    print('  把以上输出贴回即可判读。')


if __name__ == '__main__':
    main()
