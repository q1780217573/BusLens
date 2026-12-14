from pathlib import Path
import can,time
class Volumes:
    def __init__(self,path,mode=0,limit=0):
        self.path=Path(path);self.mode=mode;self.limit=limit;self.writer=None;self.failed=None;self.paths=[];self.open()
    def open(self):
        p=self.path if not self.paths else self.path.with_name(f'{self.path.stem}_{len(self.paths)+1:04}.blf');self.writer=can.BLFWriter(p.open('xb'));self.paths.append(p);self.n=0;self.start=time.monotonic()
    def on_message_received(self,m):
        if self.failed:raise OSError(self.failed)
        try:
            if self.n and ((self.mode==1 and self.n>=self.limit) or (self.mode==2 and time.monotonic()-self.start>=self.limit) or (self.mode==3 and self.writer.file_size()>=self.limit*1024*1024)):
                self.stop();self.open()
            self.writer.on_message_received(m);self.n+=1
        except Exception as exc:self.failed=str(exc);raise
    def stop(self):
        w=self.writer;self.writer=None
        if w:w.stop()
