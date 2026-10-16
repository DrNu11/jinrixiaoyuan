import json,os,sys,base64,time
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
from Crypto.Cipher import AES, DES
from gmssl.sm4 import CryptSM4, SM4_ENCRYPT
REAL=json.loads(open('real_submit_body.json').read())
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
UA='Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24'
H={'Content-Type':'application/json','User-Agent':UA,'Cpdaily-Extension':'1'}
FORM=json.dumps({'signInstanceWid':'153407','longitude':'115.4855','latitude':'35.2872',
  'position':'菏泽职业学院9号楼','isMalposition':0,'abnormalReason':'','signPhotoUrl':'',
  'ticket':'','uaIsCpadaily':True,'signVersion':'1.0.0'},separators=(',',':'))
def pad(b,n): p=n-len(b)%n; return b+bytes([p])*p
def b64(b): return base64.b64encode(b).decode()
def test(tag,bs):
    b=dict(REAL); b['bodyString']=bs
    for _ in range(2):
        try:
            r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(b),verify=False,timeout=25)
            t=r.text.strip()
            if not t: time.sleep(1.2); continue
            ok='"code":"4"' not in t
            print('%-50s %s %s'%(tag,t[:88],'<<< ✅ 命中' if ok else ''))
            return ok
        except Exception as ex: time.sleep(1)
    print('%-50s (空响应)'%tag); return False
print('基线:', end=' '); test('真机 bodyString', REAL['bodyString'])
print()
cands=[]
K16=[b'abcdfe0987612345',b'SASEoK4Pa5d4SssO',b'XCE927==XCE927==',b'1234567890abcdef',
     b'1234567890123456',b'wisedu1234567890',b'cpdaily123456789']
IVS={'1..8,1..8':bytes(range(1,9))*2,'0*16':b'\x00'*16,'1..16':bytes(range(1,17)),
     '1..8+0*8':bytes(range(1,9))+b'\x00'*8,'0x30*16':b'0'*16}
for k in K16:
    try: cands.append(('AES-ECB '+k.decode(), lambda k=k: b64(AES.new(k,AES.MODE_ECB).encrypt(pad(FORM.encode(),16)))))
    except Exception: pass
for k in (b'abcdfe0987612345',b'SASEoK4Pa5d4SssO'):
    for ivn,iv in IVS.items():
        cands.append(('AES-CBC %s %s'%(ivn,k.decode()), lambda k=k,iv=iv: b64(AES.new(k,AES.MODE_CBC,iv).encrypt(pad(FORM.encode(),16)))))
    for mn,mode in (('CFB',AES.MODE_CFB),('OFB',AES.MODE_OFB)):
        cands.append(('AES-%s 1..8,1..8 %s'%(mn,k.decode()), lambda k=k,mode=mode: b64(AES.new(k,mode,bytes(range(1,9))*2).encrypt(FORM.encode()))))
for k in (b'abcdfe0987612345',b'SASEoK4Pa5d4SssO'):
    def sm4(k=k):
        cr=CryptSM4(); cr.set_key(k,SM4_ENCRYPT); return b64(cr.crypt_ecb(pad(FORM.encode(),16)))
    cands.append(('SM4-ECB '+k.decode(), sm4))
hits=[]
for tag,fn in cands:
    try:
        if test(tag,fn()): hits.append(tag)
    except Exception as ex: print('%-50s EXC %s'%(tag,str(ex)[:40]))
print('\n命中:', hits or '无')
