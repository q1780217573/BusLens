from beta import *
from ui.signal_picker import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent,QTimer
from unittest.mock import patch
from core.bindings import bind
from PySide6.QtWidgets import QMenu
import traceback,tempfile
app=QApplication([]);app.setStyle('Fusion');errors=[]
def err(*args):errors.append(str(args[1]));traceback.print_exception(*args);app.exit(3)
sys.excepthook=err
import faulthandler
faulthandler.dump_traceback_later(9,exit=True)
def guard():
    modal=app.activeModalWidget()
    if modal:print('unexpected modal',modal.windowTitle(),modal.text() if hasattr(modal,'text') else '',flush=True);modal.reject()
timer=QTimer();timer.timeout.connect(guard);timer.start(500)
with tempfile.TemporaryDirectory(dir=HOME) as temp:
    w=Desktop(Path(temp));w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.engine.setAttribute(Qt.WA_DontShowOnScreen);w.engine.example();w.demo();w.bus.tick();QTest.qWait(220);a,d=[x.widget() for x in w.views.values()];item=d.grid.topLevelItem(0).child(0);k=item.binding.key;v=w.new(3).widget();g=w.new(2).widget();QTest.qWait(180)
    def activate():
        menu=app.activePopupWidget();assert menu is not None;menu.hide();invoke(menu)
    def invoke(menu,*args):
        choices=[x for x in menu.actions() if not x.isSeparator()];assert '添加信号' in choices[0].text();choices[0].trigger()
    with patch.object(Picker,'exec',return_value=0) as calls:
        for view in (v,g):
            QTimer.singleShot(80,lambda:activate());view.menu(QPoint());QTest.mouseDClick(view.grid.viewport(),Qt.LeftButton,pos=QPoint(15,10));QTest.qWait(70);view.plus.click()
        assert calls.call_count==6,calls.call_count
    menu=QMenu(w);targets(menu,w,lambda dest:dest.add([item.binding]));menu.actions()[0].menu().actions()[0].trigger();assert k in v.rows and len(w.views)==4
    class Drop:
        def __init__(self,source):self.obj=source;self.done=False
        def mimeData(self):md=QMimeData();md.setData(MIME,b'1');return md
        def accept(self):self.done=True
        def source(self):return self.obj
        def setDropAction(self,x):assert x==Qt.CopyAction
        def ignore(self):raise AssertionError
    d.grid._drag_entries=[item.binding];ev=Drop(d.grid);g.dragEnterEvent(ev);assert ev.done;ev.done=False;g.dropEvent(ev);assert ev.done and len(g.rows)==1;d.grid._drag_entries=[]
    t=next(iter(g.cap.items.values()));w.bus.tick();g.render(True);assert t.count==1;g.pause.click();w.bus.tick();assert t.count==2;assert g.frozen[k].count==1;g.pause.click();assert not g.frozen;v.grid.selectAll();v.remove();assert not v.rows;w.publish_manual((532,False),bytes(8),w.engine.db,1);assert t.count==2
    v.add([bind('手动解析',(532,False),True,w.engine.db,w.engine.db[532,False]['signals'][0])]);w.engine.snapshot((532,False),bytes(8));assert next(iter(v.cap.items.values())).count==1
    dlg=Picker(v,'CAN1');dlg.frames.setCurrentItem(dlg.nodes[532,False]);dlg.toggle(1);dlg.accept();assert len(v.rows)==8;g.add([t.b for t in v.cap.items.values()]);w.bus.tick();assert len(g.rows)==8 and sum(t.count>0 for t in g.cap.items.values())>=7
    path=Path(temp)/'bad.json';path.write_text('{"schema":"buslens.watch/1","bindings":[{}]}','utf8');n=len(g.rows)
    try:g.restore_file(path);raise AssertionError
    except ValueError:pass
    assert len(g.rows)==n;w.close();QApplication.processEvents();assert not errors,errors;print('UI entry PASS 6, existing target, drop handler, pause, manual, 8 bindings and bad import')
