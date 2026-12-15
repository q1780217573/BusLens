from beta import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint,QEvent,QPointF
from PySide6.QtGui import QMouseEvent
import sys,tempfile,traceback

def check(pics=None):
 app=QApplication.instance();errors=[];hook=sys.excepthook
 def catch(*ex):errors.append(str(ex[1]));traceback.print_exception(*ex)
 sys.excepthook=catch
 def shot(w,n):
  if pics:assert w.grab().save(str(pics/(n+'.png')))
 try:
  with tempfile.TemporaryDirectory() as td:
   w=Desktop(Path(td));w.showNormal();w.resize(1250,750);QTest.qWait(230);a=w.studio.layout;dev=w.device;one,two=w.views.values();assert not w.ch.sessions
   def send(d,q,release=False):
    cap=d.caption;t=QEvent.MouseButtonRelease if release else QEvent.MouseMove;btn=Qt.LeftButton if release else Qt.NoButton
    ev=QMouseEvent(t,QPointF(cap.mapFromGlobal(q)),QPointF(q),btn,Qt.NoButton if release else Qt.LeftButton,Qt.NoModifier);QApplication.sendEvent(cap,ev)
   def hold(d):QTest.mousePress(d.caption,Qt.LeftButton,pos=QPoint(48,10))
   def drop(d,q):send(d,q,True);QTest.qWait(130);assert a.drag is None and not a.hint.isVisible()
   left=w.mapToGlobal(QPoint(15,330));right=w.mapToGlobal(QPoint(w.width()-12,330));outside=w.mapToGlobal(QPoint(w.width()+65,170));before=dev.width();hold(dev);send(dev,right);assert a.target[1]==6;drop(dev,right);print('right',dev.geometry(),w.dockWidgetArea(dev));assert w.dockWidgetArea(dev)==Qt.RightDockWidgetArea and dev.x()>w.width()/2
   hold(dev);send(dev,left);assert a.target[1]==5;shot(w,'设备归位预览');drop(dev,left);assert w.dockWidgetArea(dev)==Qt.LeftDockWidgetArea and dev.x()<12 and dev.height()>w.height()*.7
   print('device left',before,dev.width());hold(dev);send(dev,outside);assert a.ghost.isVisible();q=a.ghost.pos();send(dev,outside+QPoint(51,45));assert (a.ghost.pos()-q-QPoint(51,45)).manhattanLength()<5;drop(dev,outside);assert dev.isFloating();g=dev.geometry();hold(dev);send(dev,outside+QPoint(22,80));assert dev.geometry()!=g;QTest.keyClick(w,Qt.Key_Escape);assert a.drag is None and (dev.pos()-g.topLeft()).manhattanLength()<8
   hold(dev);send(dev,left);drop(dev,left);assert not dev.isFloating() and dev.x()<12;print('device floating/cancel PASS')
   hold(two);send(two,outside);assert a.ghost and a.ghost.isVisible();screens=app.screens();other=next((s for s in screens if s!=w.screen()),None)
   if other:
    target=other.availableGeometry().center();send(two,target);QTest.qWait(110);print('second screen',a.ghost.geometry(),target);assert a.ghost.geometry().contains(target);drop(two,target);assert two.isFloating() and two.screen()==other
   else:drop(two,outside)
   hold(two);target=one.mapToGlobal(QPoint(one.width()//2,one.height()-15));send(two,target);drop(two,target);assert not two.isFloating() and two.y()>one.y();a.undo();QTest.qWait(100);assert two.isFloating();two.redock();print('view drag + undo PASS')
   for idx,rx,ry in [(0,.05,.5),(1,.95,.5),(2,.5,.05),(3,.5,.95),(4,.5,.5)]:
    one.raise_();QTest.qWait(80);hold(two);pt=one.mapToGlobal(QPoint(int(one.width()*rx),int(one.height()*ry)));send(two,pt);assert a.target and a.target[1]==idx,(idx,a.target);drop(two,pt)
    print('geometry',idx,one.geometry(),two.geometry(),one.isFloating(),two.isFloating(),one.isVisible(),two.isVisible(),w.tabifiedDockWidgets(one),one.objectName(),two.objectName(),w.dockWidgetArea(two));assert [two.x()<one.x(),two.x()>one.x(),two.y()<one.y(),two.y()>one.y(),two in w.tabifiedDockWidgets(one)][idx],(idx,one.geometry(),two.geometry());a.undo();QTest.qWait(80)
   print('four edges + tab PASS');one.toggle_float();two.toggle_float();QTest.qWait(130);hold(one);pt=w.mapToGlobal(QPoint(570,250));send(one,pt);assert a.target[1]==8;drop(one,pt);assert not one.isFloating();two.redock();a.home_device();QTest.qWait(120)
   w.engine.example();w.manual();QTest.qWait(180);assert not w.engine.channelbar.isVisible() and not w.engine.rail.isVisible() and w.engine.bottom.isVisible();shot(w.engine,'离线解析');print('analysis',w.engine.pages.isVisible(),w.engine.pages.size(),w.engine.workspace.parse.isVisible());assert w.engine.workspace.parse.isVisible();w.engine.workspace.reveal()
   QTest.qWait(90);assert w.engine.workspace.log.isVisible()
   w.summary();assert w.engine.pages.currentWidget() is w.ch;w.manual();w.engine.hide();w.demo();QTest.qWait(450);w.stop();shot(w,'工作台浅色')
   w.flip.click();assert w.curtains;w.wave.pause();w.wave.setCurrentTime(265);app.processEvents();shot(w,'瀑布中段');assert .48<w.curtains[0].level<.52
   w.wave.resume();QTest.qWait(620);assert not w.curtains and w.engine._pending_theme==2;shot(w,'工作台深色')
   w.flip.click();QTest.qWait(90)
   w.flip.click();QTest.qWait(730);assert not w.curtains and w.ini.value('dark',False,type=bool)
   w.manual();assert w.engine.dark;w.theme(False);QTest.qWait(720);print('end',len(w.curtains),w.engine.dark,w.wave.state(),w.wave.currentTime(),w.engine.theme.currentIndex());assert not w.curtains and not w.engine.dark;assert not errors,errors;w.close();print('analysis + transition PASS');return True
 finally:sys.excepthook=hook
if __name__=='__main__':
 app=QApplication([]);app.setStyle('Fusion');check(ROOT.parents[1]/'图片/BusLens/V4.0.0')



