"""Run with a local integer DBC argument. Does not save its contents."""
from pathlib import Path
from core.dbc import parse_dbc,decode_dbc_text
from core.codec import compile_message,decode_message,pack_message
from core.precision import text
from decimal import Decimal,localcontext
from fractions import Fraction
from tempfile import TemporaryDirectory
import sys,random,re,hashlib,json,time
from collections import Counter


def independent(data,s):
    # Deliberately walk the DBC sawtooth, not the codec's shift plan.
    little=s['byte_order'];i=s['start_bit'];v=0
    for j in range(s['length']):
        b=(data[i//8]>>(i%8))&1
        if little:v|=b<<j;i+=1
        else:v=v*2+b;i=i-1 if i%8 else i+15
    if s['is_signed'] and v>>(s['length']-1):v-=1<<s['length']
    return v

def verify(path):
    sha=lambda:hashlib.sha256(path.read_bytes()).hexdigest();before=sha();db=parse_dbc(path)[0];src=decode_dbc_text(path);rng=random.Random(15106);summary={'sha256':before,'messages':len(db),'signals':sum(len(m['signals']) for m in db.values()),'issues':len(db.issues),'wide':[],'frames':0,'comparisons':0};assert not db.blocked
    assert summary['messages']==len(re.findall(r'^BO_\s+\d+\s+\w+\s*:\s*[1-9]\d*\s',src,re.M));assert summary['signals']==len(re.findall(r'^\s*SG_\s+\w+',src,re.M))
    for m in db.values():
        size=m['dlc'];vectors=[bytes(size),bytes([255])*size,bytes(range(size)),bytes(reversed(range(size))),bytes([170])*size,bytes([85])*size]+[rng.randbytes(size) for _ in range(10)]
        wide=[s for s in m['signals'] if s['length']>64]
        if wide:
            vectors.extend((1<<i).to_bytes(size,'big') for i in range(size*8));vectors.extend(rng.randbytes(size) for _ in range(100));vectors.append(((1<<(size*8))-2).to_bytes(size,'big'))
            for sig in wide:summary['wide'].append(dict(line=sig['line'],width=sig['length'],cases=len(vectors)))
        for data in vectors:
            vals={}
            for s,v,x in decode_message(data,m):
                assert v==independent(data,s),(s['line'],'raw');assert Fraction(x)==v*Fraction(s['factor'])+Fraction(s['offset']),(s['line'],'scaled');vals[s['name']]=text(x);summary['comparisons']+=1
            assert pack_message(m,vals,data)==data,(m['name'],'roundtrip')
            if wide and len(m['signals'])==1 and wide[0]['length']==size*8:assert pack_message(m,vals)==data
            summary['frames']+=1
    assert sha()==before;return summary


def generated():
    rng=random.Random(2048);n=0
    with localcontext() as ctx:
        ctx.prec=6
        for w in range(1,513):
            for sign in (True,False):
                for little in (True,False):
                    pos=rng.randrange(513-w);s=dict(name='S',length=w,start_bit=pos if little else pos^7,byte_order=int(little),is_signed=sign,factor=Decimal('-0.00000000000000000000000000007'),offset=Decimal('0.00000000000000000000000000003'));m=compile_message(dict(name='wide',dlc=64,signals=[s]));data=rng.randbytes(64);_,v,x=decode_message(data,m)[0];assert v==independent(data,s);assert Fraction(x)==Fraction(s['factor'])*v+Fraction(s['offset']);assert pack_message(m,{'S':text(x)},data)==data;n+=1
                    for raw in (-(1<<(w-1)) if sign else 0,(1<<(w-sign))-1):
                        physical=Fraction(s['factor'])*raw+Fraction(s['offset']);q=physical*10**29;assert q.denominator==1;encoded=pack_message(m,{'S':f'{q.numerator}e-29'},data);assert independent(encoded,s)==raw;assert all(not ((encoded[b//8]^data[b//8])>>(b%8)&1) for b in set(range(512))-set(s['plan'].bits));n+=1
    return n

if __name__=='__main__':
    result=verify(Path(sys.argv[1]));result['synthetic_cases']=generated();print(json.dumps(result));
    if len(sys.argv)>2:Path(sys.argv[2]).write_text(json.dumps(result,indent=2),'utf8')
