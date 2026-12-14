from beta import *
from core.volumes import Volumes
from core.logs import read
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent
import random,hashlib,zipfile,traceback
app=QApplication([]);errors=[]
def err(*x):errors.append(str(x[1]));traceback.print_exception(*x)
sys.excepthook=err
with tempfile.TemporaryDirectory(dir=HOME) as td:
    td=Path(td);w=Desktop(td);w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.engine.example();w.bus.timer.stop();w.engine.setAttribute(Qt.WA_DontShowOnScreen);lab=w.engine.lab;lab.path=ROOT/'样例/混合.trc';lab.files=[lab.path]*2;lab.step.setValue(6);lab.advance();assert lab.played==6 and not lab.play;w.bus.flush();print('playlist 6 OK');v=Volumes(td/'压测.blf',3,1);rng=random.Random(8);hash1=hashlib.sha256();hash2=hashlib.sha256()
    for i in range(24000):
        b=rng.randbytes(64);hash1.update(b);v.on_message_received(Frame(1760000000+i/1000,1568,b,fd=True).message())
    v.stop();n=0
    for p in v.paths:
        for f in read(p):hash2.update(f.data);n+=1
    assert n==24000 and hash1.digest()==hash2.digest() and len(v.paths)>1;print('64B x',n,'volumes',len(v.paths),'identical');w.close();assert not errors,errors

