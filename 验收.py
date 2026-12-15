from beta import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent
from core.channels import Profile,Session
from core.logs import read
from unittest.mock import patch
from queue import Queue,Empty
import traceback,weakref,gc
app=QApplication([]);app.setStyle('Fusion');errors=[]
def err(*x):errors.append(str(x[1]));traceback.print_exception(*x)
sys.excepthook=err
class Fake:
    def __init__(self):self.sent=[];self.q=Queue()
    def read(self,i):
        try:return Frame(time.time(),0x705,self.q.get_nowait(),channel=i)
        except Empty:return None
    def write_one(self,f):
        self.sent.append(f)
        if f.aid==0x704:self.q.put(bytes.fromhex('0662F19041424300'))
    def close(self):pass
pics=ROOT.parents[1]/'图片/BusLens';pics.mkdir(parents=True,exist_ok=True);HOME.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(dir=HOME) as td:
    td=Path(td);w=Desktop(td);w.setAttribute(Qt.WA_DontShowOnScreen);w.resize(1366,768);w.show();w.bus.timer.stop();w.engine.setAttribute(Qt.WA_DontShowOnScreen);w.engine.error=lambda x:errors.append(str(x));w.engine.example();assert not w.ch.sessions and not w.bus.online;w.demo();a,b=[v.widget() for v in w.views.values()];w.bus.tick();QTest.qWait(220);print('default',a.count,b.count,len(b.nodes),w.size());assert a.count==4 and b.count==4 and len(b.nodes)>=8;assert w.grab().save(str(pics/'V4.0.0-主工作台.png'));c=w.new(0).widget();g=w.new(2).widget();from core.bindings import bind;g.add([bind('CAN1',(532,False),True,w.bus.db,w.bus.db[532,False]['signals'][0])]);w.bus.tick();QTest.qWait(180);assert a.count==8 and c.count==4 and next(iter(g.plots.values())).count==1;g.pause.click();c.query.setText('214');w.bus.tick();assert c.count==2;w.stop();w.theme(True);QTest.qWait(60);w.grab().save(str(pics/'V4.0.0-深色.png'));w.theme(False);w.engine.lab.path=ROOT/'样例/混合.trc';w.engine.lab.replay();w.engine.lab.origin-=1;w.engine.lab.tick();w.bus.flush();assert w.engine.lab.played==3 and a.count==15,a.count
    for mode in (False,True):
        d=w.sends[mode]=Sender(w,mode);d.setAttribute(Qt.WA_DontShowOnScreen);t=d.tabs.currentWidget();w.route(Frame(0,532,bytes.fromhex('E803DC0503018A2F')),mode,w.engine.db);assert len(t.frames)==1 and not t.params(0)[-1];t.grid.item(0,0).setCheckState(Qt.Checked);d.add();d.tabs.setCurrentIndex(0);app.processEvents();assert d.grab().save(str(pics/('V4.0.0-多页'+str(mode)+'.png')))
        if mode:t.signals.item(0,3).setText('50');assert t.frames[0].data[:2]==bytes([244,1]);dbc=t
        else:raw=t
    q=w.ch;dev=Fake();p=Profile(passive=False);s=Session(p,1,lambda _:dev);q.sessions[p.channel]=s;q.sources[1]=s;q.profiles[p.channel]=p;s.start();QTest.qWait(60);assert s.ready;w.update_devices();assert p.channel in w.physical
    w.engine.tools.windows['replay'].setAttribute(Qt.WA_DontShowOnScreen);w.open_tool('replay').hide();q.begin_record(td/'test.blf');before=a.count
    for i in range(250):s.publish(Frame(time.time(),532,bytes(8),channel=1))
    q.pump();assert a.count-before==250;print('fanout+record',a.count);assert any(k[0]==p.channel for k in a.latest)
    with patch('ui.tools_tx.ask',return_value=True):
        for t in (raw,dbc):
            t.editor.targets();t.editor.target.setCurrentIndex(1);t.start();QTest.qWait(180);assert not s.owner and dev.sent, t.status.text()
        assert len(dev.sent)==2,len(dev.sent);raw.loop.setChecked(True);raw.start();QTest.qWait(110);assert s.owner==raw;dbc.start();assert not dbc.active;w.sends[False].tabs.setCurrentIndex(1);QTest.qWait(100);assert raw.active;w.sends[False].close();QTest.qWait(90);n=len(dev.sent);QTest.qWait(210);assert len(dev.sent)==n and not s.owner
        u=w.engine.tools.diag;u.tree.setCurrentItem(u.items_by_code[34]);u.add();u.tx.setText('704');u.rx.setText('705');u.targets();u.target.setCurrentIndex(1);u.start(True);QTest.qWait(500);assert u.records and u.records[0][5]=='通过',u.records
    q.pump();q.stop_all();assert len(list(read(td/'test.blf')))==250+len(dev.sent)+1;print('verified BLF',250+len(dev.sent)+1)
    refs=[]
    for i in range(100):
        d=w.new(i%4);refs.append(weakref.ref(d.widget()));w.destroy_view(d.objectName());app.sendPostedEvents(None,QEvent.DeferredDelete)
    gc.collect();print('retained',sum(x() is not None for x in refs));assert not any(x() for x in refs)
    a.clear();c.reset_filter();c.clear();start=time.perf_counter();batch=[Frame(i/1000,532,bytes(8)) for i in range(1000)]
    for i in range(100):w.bus.send('TEST',batch,w.engine.db)
    assert a.count==c.count==100000;print('100k x2 verified',time.perf_counter()-start);w.views['view4'].hide();w.close();app.processEvents();r=Desktop(td);assert len(r.views)==4 and r.views['view4'].isHidden() and not r.ch.sessions and not r.bus.online;r.close();assert not errors,errors;print('BETA PASS')
