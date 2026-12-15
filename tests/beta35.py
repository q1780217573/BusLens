from beta import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QSettings
from ui.signal_picker import Picker
from ui.capture35 import Stream
from core.logs import read
from core.channels import Profile
from types import SimpleNamespace as NS
from threading import Event
from unittest.mock import patch
import traceback,json,csv,faulthandler
app=QApplication([]);app.setStyle('Fusion');errors=[];faulthandler.dump_traceback_later(40,exit=True)
sys.excepthook=lambda *e:(errors.append(str(e[1])),traceback.print_exception(*e))
pics=ROOT.parents[1]/'图片/BusLens/V4.0.0';pics.mkdir(exist_ok=True,parents=True)
def fail(*a):raise RuntimeError(str(a[1:]))
with tempfile.TemporaryDirectory(dir=HOME) as td,patch.object(QMessageBox,'warning',side_effect=fail),patch.object(QMessageBox,'question',side_effect=fail):
 td=Path(td);w=Desktop(td);w.show();w.resize(1500,850);s=w.studio;app.processEvents()
 frames=[Frame(1735600000+i*.015,532+i,bytes(range(n)),ext=i==2,fd=i>0,rx=i!=1,brs=i>0,channel=i%2) for i,n in enumerate([8,12,64])]
 for ext in ['blf','asc','trc','csv']:
  p=td/('record.'+ext);out=Stream(p,1,2)
  try:
   for f in frames:out(('CAN1',f))
  finally:out.close()
  assert len(out.parts)==2
  if ext=='csv':assert sum(len(list(csv.reader(q.open(encoding='utf-8-sig'))))-1 for q in out.parts)==3
  else:
   records=[a for q in out.parts for a in read(q)];assert len(records)==3
   for a,b in zip(frames,records):assert replace(b,ts=a.ts)==a,(a,b)
   assert abs(records[1].ts-records[0].ts-.015)<.00001
  print('log PASS',ext,flush=True)
 with patch('ui.channels.available',return_value=[('PCAN_PCIBUS'+str(i),i,True) for i in (1,2,3)]) as av:
  s.start_scan();s.start_scan();assert s.scan.wait(3000);QTest.qWait(100);assert av.call_count==1 and not w.ch.sessions;assert [d[0].text(0).split(' ·')[0] for d in w.physical.values()]==['空闲','其他客户端占用','PCAN-View 占用']
 from PySide6.QtWidgets import QDialog,QFileDialog
 w.bus.online.add('CAN1');r=s.logs
 with patch.object(QDialog,'exec',return_value=1),patch.object(QFileDialog,'getSaveFileName',return_value=(str(td/'long.blf'),'BLF (*.blf)')):
  r.toggle();assert r.job
  series=[replace(frames[2],ts=1800000000+i*.001,channel=4) for i in range(24000)]
  r.batch(('CAN1',series));r.status();assert r.stop();assert sum(1 for f in read(td/'long.blf') if f.data==frames[2].data)==24000
 w.bus.online.clear();out=Stream(td/'number.trc');out(('PCAN_PCIBUS1',replace(frames[1],channel=4)));out.close();assert next(read(td/'number.trc')).channel==0;print('24000 FD + physical channel mapping PASS')
 print('scan PASS');path=str((ROOT/'样例/工程验证.dbc').resolve());k='PCAN_PCIBUS1';c=w.ch
 with patch('ui.channels.Config',return_value=NS(exec=lambda:1,p=Profile(k),do_connect=True)),patch.object(c,'start') as start:c.config();start.assert_called_once()
 for i in [1,2]:
  key='PCAN_PCIBUS'+str(i);c.sessions[key]=NS(lost=0,ready=True,done=Event(),error='',p=Profile(key),db=None)
  if i==1:s.dbc(path);assert c.sessions[k].db
  else:
   from PySide6.QtWidgets import QDialog,QCheckBox
   def choose(d):d.findChildren(QCheckBox)[1].setChecked(True);return 1
   with patch.object(QDialog,'exec',choose):s.dbc(path)
   assert c.sessions[key].db
 c.sessions.clear();w.rebuild_hw();s.dbc(path);assert w.engine.db;print('direct connect + binding PASS')
 v=w.views['view1'].widget();w.views['view1'].raise_();w.bus.send('CAN1',[frames[0]],w.engine.db);QTest.qWait(200);assert v.snapshot
 ix=v.grid.model().index(0,0);QTest.mouseClick(v.grid.viewport(),Qt.LeftButton,pos=v.grid.visualRect(ix).center());assert s.last[1]==frames[0];w.bus.send('CAN1',[replace(frames[0],data=bytes(8))],w.engine.db);QTest.qWait(150)
 for typ in (False,True):
  d=w.sender(typ);QTest.qWait(160);t=d.pages()[0];app.processEvents();buttons=[b for b in t.findChildren(QPushButton) if '获取选中' in b.text()];print('buttons',typ,[b.isVisible() for b in buttons]);next(b for b in buttons if b.isVisible()).click();assert t.editor.frame and t.editor.frame.data==frames[0].data,t.status.text();assert not t.active;d.close()
 print('snapshot PASS');g=w.new(2);a=g.widget();p=Picker(a,'CAN1',(532,False));p.toggle(1);assert p.apply();p.close();g.raise_();w.stop()
 for i in range(501):
  x=round(800+200*__import__('math').sin(i/32));w.bus.send('CAN1',[Frame(1800000000+i*.02,532,x.to_bytes(2,'little')+(1200+x).to_bytes(2,'little')+bytes([(i//40)%6,i//70%2,125+i//50,i%16]),fd=True)],w.bus.db)
 assert len(next(iter(a.cap.items.values())).points)==501;QTest.qWait(350);w.stop();w.resize(1550,900);a.split.setSizes([290,900]);a.span.setValue(10);w.resizeDocks([g],[620],Qt.Vertical)
 for i in range(5):
  a.mode.setCurrentIndex(i);QTest.qWait(90);assert a.chart.grab().save(str(pics/f'图表{i}.png'));assert a.chart.hit and not errors,errors
 a.mode.setCurrentIndex(3);a.redraw();QTest.qWait(200);assert w.grab().save(str(pics/'工作台35.png'));keys=list(a.cap.items)[:2];detail=a.chart.detail(keys);QTest.qWait(150);assert detail.isVisible();detail.close();print('plot PASS')
 chart=a.chart
 from PySide6.QtCore import QPoint
 chart.grab();pt=chart.hit[0][1].currentPosition().toPoint();QTest.mouseClick(chart,Qt.LeftButton,pos=pt);assert len(a.selected())==1
 pt=chart.hit[-1][1].currentPosition().toPoint();QTest.mouseClick(chart,Qt.LeftButton,Qt.ControlModifier,pos=pt);assert len(a.selected())==2
 QTest.mousePress(chart,Qt.LeftButton,pos=QPoint(130,50));QTest.mouseMove(chart,QPoint(320,90));QTest.mouseRelease(chart,Qt.LeftButton,pos=QPoint(320,90));assert chart.zoom and a.pause.isChecked();a.pause.click();assert chart.zoom is None
 print('curve multi-select / zoom PASS')
 cap=g.caption;tar=w.views['view1'];p0=QPoint(60,9);p1=cap.mapFromGlobal(tar.mapToGlobal(QPoint(tar.width()//2,tar.height()-25)));QTest.mousePress(cap,Qt.LeftButton,pos=p0);QTest.mouseMove(cap,p1,20);assert s.layout.hint.isVisible();QTest.mouseRelease(cap,Qt.LeftButton,pos=p1);QTest.qWait(120);assert g.y()>tar.y() and not g.isFloating();s.layout.undo();print('dock preview PASS')
 for i in range(1,5):s.layout.arrange(i);app.processEvents();assert g.widget() is a and len(a.rows)==7;s.layout.undo()
 g.toggle_float();app.processEvents();g._pin_btn.click();assert g._pinned;assert s.write(td/'demo.blws');original=s.snap();assert len(s.read(td/'demo.blws')['views'])==3;w.autosave.stop();s.switch('default');app.processEvents();assert not s.file and len(w.views)==2
 s.switch(td/'demo.blws');app.processEvents();assert len(w.views)==3 and w.views['view3'].isFloating() and w.views['view3']._pinned;assert len(w.views['view3'].widget().rows)==7
 print('layout and file PASS');assert not errors,errors;s.write(td/'demo.blws');w.close();assert not w.isVisible();print('BETA35 PASS')


