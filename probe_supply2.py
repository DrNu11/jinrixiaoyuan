import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
INST='153274'; WID='200514650'; STU='11704766'
tries=[
 ('getSupplyTimeSlot {signInstanceWid}', ATT+'/getSupplyTimeSlot', {'signInstanceWid':INST}),
 ('getSupplyTimeSlot {signInstanceWid,signWid}', ATT+'/getSupplyTimeSlot', {'signInstanceWid':INST,'signWid':WID}),
 ('getSupplementAttendanceSet', ATT+'/getSupplementAttendanceSet', {}),
 ('getCheatModuleStatus', ATT+'/getCheatModuleStatus', {'signInstanceWid':INST}),
 ('changeSignStatus', ATT+'/changeSignStatus', {'signInstanceWid':INST,'signWid':WID,'stuSignWid':STU}),
]
for name,url,body in tries:
    try:
        r=c.api(url,body)
        print('%-42s -> %s'%(name, json.dumps(r,ensure_ascii=False)[:230]))
    except Exception as e:
        print('%-42s EXC %s'%(name,str(e)[:70]))
