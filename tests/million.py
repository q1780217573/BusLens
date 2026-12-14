from core.logs import Frame,convert,read,write_trc
from pathlib import Path
import time,json
out=Path('../../数据/BusLens');p=out/'百万帧.trc';dst=p.with_suffix('.blf');t=time.perf_counter()
write_trc(p,(Frame(i*.001,i%512,i.to_bytes(8,'little'),fd=bool(i%2),rx=bool(i%3)) for i in range(1000000)))
a=time.perf_counter();n=convert(p,dst);b=time.perf_counter();assert n==1000000
for i,f in enumerate(read(dst)):
    assert int.from_bytes(f.data,'little')==i and f.fd==bool(i%2) and f.rx==bool(i%3)
assert i==999999
result=dict(n=n,generate=a-t,convert_verify=b-a,reread=time.perf_counter()-b);print(result);(out/'百万帧验收.json').write_text(json.dumps(result))
