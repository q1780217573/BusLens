from pathlib import Path
from core.codec import decode_message,pack_message,compile_message
from core.dbc import parse_dbc
import random,cantools,math
from cantools.database.can import Message,Signal
rng=random.Random(420)
p=Path('样例/工程验证.dbc');lib=cantools.database.load_file(p,encoding='utf8');db=parse_dbc(p)[0]
assert len(lib.messages)==len(db)==5
for ref in lib.messages:
    m=db[ref.frame_id,ref.is_extended_frame]
    for i in range(100):
        data=rng.randbytes(ref.length)
        if m['switch']:data=bytes([1+i%2])+data[1:]
        actual={s['name']:x for s,v,x in decode_message(data,m)}
        external=ref.decode(data,decode_choices=False)
        assert actual.keys()==external.keys()
        assert all((v==external[n] if isinstance(external[n],int) else math.isclose(float(v),external[n],rel_tol=2e-15,abs_tol=1e-15)) for n,v in actual.items()),(ref.name,actual)
        assert pack_message(m,actual,data)==data,ref.name
for i in range(3000):
    n=rng.choice([1,4,8,12,16,32,64]);w=rng.randint(1,min(64,n*8));le=i%2;sign=bool(i&2);start=rng.randint(0,n*8-w)^(0 if le else 7)
    ref=Message(1,'m',n,[Signal('x',start,w,byte_order='little_endian' if le else 'big_endian',is_signed=sign)],is_fd=n>8)
    s=dict(name='x',length=w,start_bit=start,byte_order=le,is_signed=sign,factor=1,offset=0)
    m=compile_message(dict(name='r',dlc=n,signals=[s]));data=rng.randbytes(n);x=ref.decode(data,scaling=False)['x']
    assert decode_message(data,m)[0][1]==x
    assert pack_message(m,{'x':x})==ref.encode({'x':x},scaling=False)
print('cantools',cantools.__version__,'500 DBC comparisons; 3000 independent decode and encode pairs OK')
