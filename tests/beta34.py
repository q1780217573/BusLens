from beta import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QSettings
from ui.signal_picker import Picker
from types import SimpleNamespace as NS
from threading import Event
from queue import Queue
from unittest.mock import patch
import traceback,ctypes,json
app=QApplication([]);app.setStyle('Fusion');errors=[]
sys.excepthook=lambda *e:(errors.append(str(e[1])),traceback.print_exception(*e))
pics=ROOT.parents[1]/'图片/BusLens/V4.0.0'
with tempfile.TemporaryDirectory(dir=HOME) as td:
 td=Path(td);w=Desktop(td);w.show();w.poll.stop();w.engine.example();app.processEvents();calls=[]
 def submit(f,c):
  calls.append(f);q=Queue();q.put(None);return q
 src='PCAN_PCIBUS1';s=NS(index=1,ready=True,owner=None,p=NS(channel=src,alias='',fd=True,passive=False),done=Event(),submit=submit,error='',db=w.engine.db)
 with patch.object(QMessageBox,'question',side_effect=AssertionError('unexpected question')):
  for dbc in (False,True):
   dlg=Sender(w,dbc);dlg.show();t=dlg.pages()[0];e=t.editor;f=Frame(0,532,bytes(8));n=len(calls)
   if dbc:
    a=t.finder;a.query.setText('车辆速度');app.processEvents();assert a.result.count()==1
    v=a.result.viewport();pt=a.result.visualItemRect(a.result.item(0)).center();QTest.mouseClick(v,Qt.LeftButton,pos=pt);QTest.mouseDClick(v,Qt.LeftButton,pos=pt);app.processEvents();assert len(t.frames)==1 and t.frames[0].aid==532 and t.signals.currentRow()==a.result.item(0).ref[2];a.add(a.result.item(0));assert len(t.frames)==1;assert dlg.grab().save(str(pics/'信号搜索.png'))
   else:t.append(f,100,1);t.grid.selectRow(0);e.use_frame(f)
   assert len(calls)==n;w.ch.sessions[src]=s;w.ch.sources[1]=s;e.targets();e.target.setCurrentIndex(1);e.targets();assert e.send.isEnabled();e.send.click();assert len(calls)==n+1;e.targets();next(b for b in t.findChildren(QPushButton) if b.text()=='选中行单发').click();assert len(calls)==n+2;e.targets();t.start();assert t.active;t.tick();t.tick();assert len(calls)==n+3 and not t.active
   s.owner=True;e.request();t.start();s.owner=None;s.p.passive=True;e.request();t.start();assert len(calls)==n+3 and not t.active;s.p.passive=False;w.ch.sessions.clear();w.ch.sources.clear();dlg.close();print('direct + row + list, busy/passive blocked',dbc)
 g=w.new(2);m=w.new(3);a=g.widget();p=Picker(a,'CAN1',(532,False));p.toggle(1);assert p.apply();p.close();a.mode.setCurrentIndex(2);a.span.setValue(25);a.query.setText('speed');a.grid.topLevelItem(0).setCheckState(0,Qt.Unchecked);a.grid.setColumnWidth(1,215);a.grid.setColumnHidden(7,True);QTest.qWait(800);st=json.loads(QSettings(w.ini.fileName(),QSettings.IniFormat).value('views'));assert st[-2]['search']=='speed' and len(st[-2]['bindings'])==7 and not st[-2]['bindings'][0]['enabled'];print('autosave OK')
 area=w.dockWidgetArea(g);g.caption.floatbtn.click();m.caption.floatbtn.click();QTest.qWait(150);g.resize(840,410);g._pin_btn.click();app.processEvents();top=lambda d:bool(ctypes.windll.user32.GetWindowLongW(int(d.winId()),-20)&8);assert top(g) and not top(m);m._pin_btn.click();print('both',top(g),top(m));g._pin_btn.click();app.processEvents();print('after',top(g),top(m),g._pinned,m._pinned);assert not top(g) and top(m);assert m.grab().save(str(pics/'悬浮置顶.png'));g.caption.closebtn.click();assert not g.isFloating() and g.isVisible() and w.dockWidgetArea(g)==area and m.isFloating();m.close();assert not m.isFloating();print('independent pin + redock OK')
 v=w.views['view1'].widget();w.bus.send(src,[Frame(1,532,bytes(8))],w.engine.db);v.status();assert '历史缓存' in v.info.text(),v.info.text();print(v.info.text());k=g.objectName();w.close();app.processEvents();r=Desktop(td);r.show();app.processEvents();a=r.views[k].widget();assert len(a.rows)==7 and a.span.value()==25 and a.mode.currentIndex()==2 and a.query.text()=='speed' and a.grid.isColumnHidden(7) and not a.grid.topLevelItem(0).binding.enabled and not r.ch.sessions;assert a.grid.columnWidth(1)==215,a.grid.columnWidth(1);p=Picker(a);assert p.src.currentText()=='CAN1' and p.current==(532,False);p.close();r.close();assert not errors,errors;print('BETA34 PASS')