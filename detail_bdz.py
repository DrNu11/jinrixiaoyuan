import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login('20251260284','Bdz@11270615'),'x'
d=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'153657'}).get('datas') or {}
for k in ('taskName','senderUserName','currentTime','singleTaskBeginTime','singleTaskEndTime',
          'signStatus','isLate','signTime','signAddress','isPhoto','isFaceIdentify','signPhotoUrl',
          'qrUuid','isNeedExtra','signRate'):
    if k in d: print('  %-22s %s'%(k, str(d[k])[:130]))
print('--- 围栏 ---')
for p in (d.get('signPlaceSelected') or []):
    print('  %s  lon=%s lat=%s'%(p.get('address'),p.get('longitude'),p.get('latitude')))
print('--- 主账号 20251260291 今日 ---')
c2=Cpdaily(); c2.login('20251260291','5201314@Zqs')
d2=(c2.list_attendance().get('datas') or {})
print('  未签%d 已签%d'%(len(d2.get('unSignedTasks') or []),len(d2.get('signedTasks') or [])))
for t in (d2.get('unSignedTasks') or []): print('   [未签] %s inst=%s'%(t.get('taskName'),t.get('signInstanceWid')))
