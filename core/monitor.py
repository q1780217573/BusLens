"""UI-independent frame aggregation. Producer must stop before recorder.close()."""
from collections import deque
from queue import Queue,Full
from threading import Lock,Thread
from dataclasses import dataclass
from .logs import Frame

@dataclass(slots=True)
class Row:
    last: Frame
    count:int=1
    changed:int=0
    period_ms:float|None=None

class Monitor:
    def __init__(self,limit=800):
        self.lock=Lock();self.rows={};self.dirty=set();self.recent=deque(maxlen=limit);self.count=0
    def feed(self,a):
        with self.lock:
            k=a.key;r=self.rows.get(k)
            if r is None:self.rows[k]=Row(a)
            else:
                if a.rx and a.ts>r.last.ts:r.period_ms=(a.ts-r.last.ts)*1000
                r.changed+=a.data!=r.last.data;r.count+=1;r.last=a
            self.count+=1;self.dirty.add(k);self.recent.append(a)
    def poll(self,paused=False):
        if paused:return {}
        with self.lock:
            out={k:(r.last,r.count,r.changed,r.period_ms) for k in self.dirty for r in (self.rows[k],)}
            self.dirty.clear();return out

class Recorder:
    def __init__(self,sink,limit=20000):
        self.q=Queue(limit);self.sink=sink;self.written=self.dropped=self.failed=0
        self.error=None;self.closed=False
        self.worker=Thread(target=self._run,daemon=True);self.worker.start()
    def submit(self,a):
        if self.closed:raise RuntimeError('已停止录制')
        try:self.q.put_nowait(a);return True
        except Full:self.dropped+=1;return False
    def _run(self):
        while (a:=self.q.get()) is not None:
            try:self.sink(a);self.written+=1
            except Exception as e:self.error=str(e);self.failed+=1
    def close(self):
        if not self.closed:
            self.closed=True;self.q.put(None);self.worker.join()
        if self.failed or self.dropped:raise RuntimeError(f'录制不完整：失败 {self.failed}，溢出 {self.dropped}，{self.error}')
