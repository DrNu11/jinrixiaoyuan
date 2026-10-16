import json,os,sys,base64,time
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
from Crypto.Cipher import AES, DES
REAL=json.loads(open('real_submit_body.json').read())
h=json.load(open('stream3.har')); e=h['log']['entries'][6]
REAL_EXT=[x['value'] for x in e['request']['headers'] if x['name'].lower()=='cpdaily-extension'][0].replace(' ','')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
UA='Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24'
H={'Content-Type':'application/json','User-Agent':UA,'Cpdaily-Extension':REAL_EXT}
FORM=json.dumps({'signInstanceWid':'153407','longitude':'115.4855','latitude':'35.2872',
  'position':'菏泽职业学院9号楼','isMalposition':0,'abnormalReason':'','signPhotoUrl':'',
  'ticket':'','uaIsCpadaily':True,'signVersion':'1.0.0'})
def pad(b,n): p=n-len(b)%n; return b+bytes([p])*p
def test(tag,bs,retries=2):
    b=dict(REAL); b['bodyString']=bs
    for a in range(retries):
        try:
            r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(b),verify=False,timeout=25)
            t=r.text.strip()
            if not t:                      # 空响应 → 重试
                time.sleep(1.5); continue
            ok = ('"code":"4"' not in t)
            print('%-48s %s %s'%(tag,t[:100],'✅ 非code4!' if ok else ''))
            return ok
        except Exception as ex:
            print('%-48s EXC %s'%(tag,str(ex)[:40])); time.sleep(1)
    print('%-48s (空响应x%d)'%(tag,retries)); return False
cands=[]
for k in (b'abcdfe0987612345',b'SASEoK4Pa5d4SssO'):
    cands.append(('AES-ECB '+k.decode(), lambda k=k: base64.b64encode(AES.new(k,AES.MODE_ECB).encrypt(pad(FORM.encode(),16))).decode()))
    for ivn,iv in (('1..8,1..8',bytes(range(1,9))*2),('1..8+0*8',bytes(range(1,9))+b'\x00'*8),
                   ('0*16',b'\x00'*16),('1..16',bytes(range(1,17))),('0x30*16',b'0'*16)):
        cands.append(('AES-CBC %s %s'%(ivn,k.decode()), lambda k=k,iv=iv: base64.b64encode(AES.new(k,AES.MODE_CBC,iv).encrypt(pad(FORM.encode(),16))).decode()))
for k in (b'XCE927==',):
    cands.append(('DES-ECB '+k.decode(), lambda k=k: base64.b64encode(DES.new(k,DES.MODE_ECB).encrypt(pad(FORM.encode(),8))).decode()))
    cands.append(('DES-CBC 1..8 '+k.decode(), lambda k=k: base64.b64encode(DES.new(k,DES.MODE_CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08').encrypt(pad(FORM.encode(),8))).decode()))
print('基线对照:')
test('真机 bodyString', REAL['bodyString'])
found=[]
for tag,fn in cands:
    try:
        if test(tag, fn()): found.append(tag)
    except Exception as ex: print('%-48s EXC %s'%(tag,str(ex)[:40]))
print('\n命中:', found or '无')
