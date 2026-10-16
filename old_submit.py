import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'152635'}).get('datas') or {}
pl=dd.get('signPlaceSelected') or [{}]
p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0])
def go(inst,ticket,ua):
    body={'signInstanceWid':inst,'longitude':p.get('longitude'),'latitude':p.get('latitude'),
          'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'',
          'ticket':ticket,'uaIsCpadaily':ua,'isNeedExtra':0,'extraFieldItems':[]}
    H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
       'User-Agent':UA,'extension':'1','sign':'1'}
    r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=20)
    return r.text[:190]
print('对照矩阵（老实例 152635 / 今天已签 153274）：')
print('-'*92)
for inst,label in [('152635','10-08 未签(窗口已关)'),('153274','10-13 已签')]:
    for ua in (False,True):
        print('%-24s uaIsCpadaily=%-5s -> %s'%(label,ua,go(inst,'',ua)))
