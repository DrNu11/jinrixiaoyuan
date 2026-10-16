import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
d=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'153274'}).get('datas') or {}
for k in ('taskName','signStatus','isLate','signTime','signAddress','longitude','latitude',
          'signPhotoUrl','isMalposition','singleTaskBeginTime','singleTaskEndTime',
          'currentTime','stuSignWid','senderUserName'):
    print('%-22s %s'%(k, str(d.get(k))[:130]))
