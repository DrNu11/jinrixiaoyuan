"""查寝任务监视器 —— 只读，不提交

定位：服务器端唯一被实测验证可靠的部分。
在任务窗口内轮询查寝任务列表，任务一出现就打印完整详情并提示你去手机操作。

已实测确认可用（2026-09-24）：
  - IAP 登录（明文密码 + 大写验证码）
  - getStuAttendacesInOneDay  列任务
  - detailSignInstance        读详情（围栏 / isPhoto / isFaceIdentify）
  - getUploadPolicy           取 OSS 上传凭证

本脚本【不会】调用 checkValidation / submitSign。
原因见同目录 ../成功路线-最终版.md：提交前风控是服务端按需触发的条件式校验，
空设备字段的服务器请求已被实测判定 validation:true，纯脚本提交无可靠成功证据。

用法:
    CPD_USER=学号 CPD_PASS=密码 .venv/bin/python watch_attendance.py
    CPD_USER=... CPD_PASS=... .venv/bin/python watch_attendance.py --interval 30 --for 1800

参数:
    --interval N   轮询间隔秒数，默认 60
    --for N        总运行秒数，默认 2400（40 分钟，覆盖 22:00-22:20 窗口）
    --once         只查一次就退出
"""
import argparse
import json
import os
import sys
import time

from cpdaily import ATT, Cpdaily

# 签到提交相关字段——出现即说明任务要求这些，但不代表我们能过
FLAG_NAMES = {
    'isPhoto': '需要拍照',
    'isFaceIdentify': '人脸识别',
    'isNeedExtra': '需要附加字段',
}


def snapshot(c):
    """取一次任务列表，返回 (unSigned, signed, raw)"""
    d = c.list_attendance()
    if d.get('code') != '0':
        return None, None, d
    datas = d.get('datas') or {}
    return datas.get('unSignedTasks') or [], datas.get('signedTasks') or [], d


def describe(c, task):
    """读任务详情，打印围栏和闸门字段"""
    inst = task.get('signInstanceWid')
    wid = task.get('signWid')
    print('  任务: %s' % task.get('taskName'))
    print('  signInstanceWid=%s  signWid=%s' % (inst, wid))
    print('  时间: %s ~ %s' % (task.get('startTime'), task.get('endTime')))

    detail = c.api(ATT + '/detailSignInstance',
                   {'signWid': wid, 'signInstanceWid': inst})
    if detail.get('code') != '0':
        print('  详情读取失败: %s' % json.dumps(detail, ensure_ascii=False)[:200])
        return

    dd = detail.get('datas') or {}
    flags = []
    for k, label in FLAG_NAMES.items():
        if dd.get(k):
            flags.append('%s(%s=1)' % (label, k))
    print('  闸门: %s' % (' / '.join(flags) if flags else '无'))

    places = dd.get('signPlaceSelected') or []
    print('  围栏: %d 个' % len(places))
    for p in places[:3]:
        print('    - %s  lon=%s lat=%s r=%s' %
              (p.get('address'), p.get('longitude'), p.get('latitude'), p.get('radius')))
    if len(places) > 3:
        print('    ... 另 %d 个' % (len(places) - 3))
    return dd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--interval', type=int, default=60)
    ap.add_argument('--for', dest='total', type=int, default=2400)
    ap.add_argument('--once', action='store_true')
    args = ap.parse_args()

    user, pwd = os.environ.get('CPD_USER'), os.environ.get('CPD_PASS')
    if not (user and pwd):
        print('用法: CPD_USER=学号 CPD_PASS=密码 python watch_attendance.py')
        return 1

    c = Cpdaily()
    print('登录中...')
    if not c.login(user, pwd):
        print('登录失败'); return 2
    print('登录成功\n')

    seen = set()
    deadline = time.time() + args.total
    round_no = 0

    while True:
        round_no += 1
        uns, signed, raw = snapshot(c)
        stamp = time.strftime('%H:%M:%S')

        if uns is None:
            print('[%s] 会话可能已失效: %s' % (stamp, json.dumps(raw, ensure_ascii=False)[:160]))
            print('  → 重新登录')
            if not c.login(user, pwd):
                print('  重登失败，退出'); return 2
            time.sleep(5); continue

        print('[%s] 未签 %d 个 / 已签 %d 个' % (stamp, len(uns), len(signed)))

        for t in uns:
            key = t.get('signInstanceWid')
            if key in seen:
                continue
            seen.add(key)
            print('\n★ 新任务出现 —— 现在去手机操作 ★')
            describe(c, t)
            print()

        for t in signed:
            key = 'signed:' + str(t.get('signInstanceWid'))
            if key not in seen:
                seen.add(key)
                print('  ✔ 已完成: %s' % t.get('taskName'))

        if args.once or time.time() >= deadline:
            break
        time.sleep(args.interval)

    print('\n监视结束。共 %d 轮。' % round_no)
    return 0


if __name__ == '__main__':
    sys.exit(main())
