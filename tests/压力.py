from pathlib import Path
from core.logs import Frame, read_trc, write_trc
from core.monitor import Monitor,Recorder
import time,json,sys
out=Path(sys.argv[1]); n=int(sys.argv[2]); start=time.perf_counter();mon=Monitor();f=out.open('xb');rec=Recorder(lambda a:f.write(a.data));peak=0
for i in range(n):
    target=start+i/5000
    if not i%100 and target>time.perf_counter():time.sleep(target-time.perf_counter())
    a=Frame(i/5000,i%300,i.to_bytes(8,'little'))
    mon.feed(a);rec.submit(a)
    if i%100==0:
        peak=max(peak,rec.q.qsize());mon.poll(paused=i<n//2)
rec.close();f.close();elapsed=time.perf_counter()-start
with out.open('rb') as f:
    for i in range(n):assert int.from_bytes(f.read(8),'little')==i
    assert not f.read()
assert mon.count==rec.written==n
result=dict(frames=n,written=rec.written,dropped=rec.dropped,errors=rec.failed,seconds=elapsed,peak_sample=peak,display=len(mon.recent),rate=n/elapsed,verified=n)
out.with_suffix('.json').write_text(json.dumps(result));print(result)
