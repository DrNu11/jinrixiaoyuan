import json,os,sys,base64
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
from Crypto.Cipher import AES, DES
REAL=json.loads(open('real_submit_body.json').read())
h=json.load(open('stream3.har')); e=h['log']['entries'][6]
EXT=[x['value'] for x in e['request']['headers'] if x['name'].lower()=='cpdaily-extension'][0].replace(' ','')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
UA='Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24'
H={'Content-Type':'application/json','User-Agent':UA,'Cpdaily-Extension':EXT}
FORM=json.dumps({'signInstanceWid':'153407','longitude':'115.4855','latitude':'35.2872',
                 'position':'菏泽职业学院9号楼','isMalposition':0,'abnormalReason':'',
                 'signPhotoUrl':'','ticket':'','uaIsCpadaily':True,'signVersion':'1.0.0'})
def pkcs7(b,n): p=n-len(b)%n; return b+bytes([p])*p
def enc_aes_ecb(k): 
    return base64.b64encode(AES.new(k,AES.MODE_ECB).encrypt(pkcs7(FORM.encode(),16))).decode()
def enc_aes_cbc(k,iv):
    return base64.b64encode(AES.new(k,AES.MODE_CBC,iv).encrypt(pkcs7(FORM.encode(),16))).decode()
def enc_des(mode,k,iv=None):
    C=DES.new(k,mode,iv) if iv else DES.new(k,mode)
    return base64.b64encode(C.encrypt(pkcs7(FORM.encode(),8))).decode()
def test(tag,bs):
    b=dict(REAL); b['bodyString']=bs
    r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(b),verify=False,timeout=20)
    t=r.text
    hit='✅✅✅ 命中!' if '"code":"4"' not in t and '"code":4' not in t else ''
    print('%-46s %s %s'%(tag, t[:110], hit))
    return bool(hit)
IV8=b'\x01\x02\x03\x04\x05\x06\x07\x08'
IV16=bytes(range(1,9))+bytes(range(1,9))
cands=[]
for k in (b'abcdfe0987612345',b'SASEoK4Pa5d4SssO'):
    cands.append(('AES-ECB %s'%k.decode(), lambda k=k: enc_aes_ecb(k)))
    cands.append(('AES-CBC iv=1..8,1..8 %s'%k.decode(), lambda k=k: enc_aes_cbc(k,IV16)))
    cands.append(('AES-CBC iv=1..8+01*8 %s'%k.decode(), lambda k=k: enc_aes_cbc(k,IV8+b'\x01'*8)))
for k in (b'XCE927==',):
    cands.append(('DES-ECB %s'%k.decode(), lambda k=k: enc_des(DES.MODE_ECB,k)))
    cands.append(('DES-CBC %s iv=1..8'%k.decode(), lambda k=k: enc_des(DES.MODE_CBC,k,IV8)))
found=None
for tag,fn in cands:
    try:
        if test(tag, fn()): found=tag; break
    except Exception as ex: print('%-46s EXC %s'%(tag,str(ex)[:50]))
print('\n结论:', found or '全部 code 4 —— 以上都不对')
