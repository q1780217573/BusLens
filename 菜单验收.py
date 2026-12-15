from beta import *
from display import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent,QItemSelectionModel
from PySide6.QtGui import QMouseEvent
from pathlib import Path
from collections import Counter
import tempfile,sys,traceback


def bg(widget,rect,name):
    px=widget.grab();d=px.devicePixelRatio();im=px.toImage();assert not im.isNull()
    r=rect.intersected(widget.rect()).adjusted(3,2,-3,-2);assert r.width()>10 and r.height()>2,(r,name)
    count=Counter(im.pixelColor(int(x*d),int(y*d)).name() for y in range(r.top(),r.bottom(),2) for x in range(r.left(),r.right(),3));c,n=count.most_common(1)[0]
    return c,round(n/count.total(),2)


def run():
    errors=[];sys.excepthook=lambda *e:(errors.append(str(e[1])),traceback.print_exception(*e));baseline='--base' in sys.argv
    base=ROOT.parents[1]/'图片/BusLens/V4.0.0';base.mkdir(parents=True,exist_ok=True);HOME.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        w=Desktop(Path(tmp));w.setAttribute(Qt.WA_DontShowOnScreen);w.resize(1366,768);w.show();QTest.qWait(170);v=w.views['view1'].widget();tot=[]
        def combo_check(c,label):
            assert c.count()>=2,label
            c.setCurrentIndex(0);c.view().window().setAttribute(Qt.WA_DontShowOnScreen);c.showPopup();QTest.qWait(45);t=c.view();a,b=[t.model().index(i,0) for i in [0,1]];vp=t.viewport();rect=lambda x:t.visualRect(x)
            def colors():return [bg(vp,rect(index),label) for index in [a,b]]
            old=colors();QTest.keyClick(t,Qt.Key_Down);QTest.qWait(25);new=colors();ix=t.currentIndex().row();vp.grab().save(str(base/(label+'.png')));pt=rect(a).center();ev=QMouseEvent(QEvent.MouseMove,pt,vp.mapToGlobal(pt),Qt.NoButton,Qt.NoButton,Qt.NoModifier);QApplication.sendEvent(vp,ev);QTest.qWait(30);hover=colors();hi=t.currentIndex().row();c.hidePopup();print(label,'initial,key,hover',old,new,hover,ix,hi,flush=True);tot.append((label,old,new,hover,ix,hi))
        def menu_check(m,label):
            m.setAttribute(Qt.WA_DontShowOnScreen);m.popup(QPoint(50,60));QTest.qWait(40);a,b=[x for x in m.actions() if x.isVisible() and x.isEnabled() and not x.isSeparator()][:2];m.setActiveAction(a);QTest.qWait(25)
            def colors():return [bg(m,m.actionGeometry(x),label) for x in (a,b)]
            old=colors();QTest.keyClick(m,Qt.Key_Down);QTest.qWait(25);new=colors();ix=int(m.activeAction()==b);m.grab().save(str(base/(label+'.png')));pt=m.actionGeometry(a).center();QApplication.sendEvent(m,QMouseEvent(QEvent.MouseMove,pt,m.mapToGlobal(pt),Qt.NoButton,Qt.NoButton,Qt.NoModifier));QTest.qWait(25);hover=colors();hi=int(m.activeAction()!=a);m.hide();print(label,old,new,hover,ix,hi,flush=True);tot.append((label,old,new,hover,ix,hi))
        for name,dark,contrast in [('浅色',False,False),('深色',True,False),('高对比',False,True),('深色高对比',True,True)]:
            w.theme(dark);w.display.store(w.screen(),dict(DEFAULT,contrast=contrast));QTest.qWait(160);prefix=('旧版' if baseline else '修复')+name;combo_check(v.channel,prefix+'通道');menu_check(w.menus[2],prefix+'新增视图')
        if not baseline:
            w.theme(False);w.display.store(w.screen(),dict(DEFAULT,zoom=125));QTest.qWait(180)
            w.engine.setAttribute(Qt.WA_DontShowOnScreen);w.engine.show();w.engine.example()
            db=Sender(w,True);raw=Sender(w,False);u=w.engine.tools.windows['uds'];r=w.engine.tools.windows['replay']
            for dlg in [db,raw,u,r]:dlg.setAttribute(Qt.WA_DontShowOnScreen);dlg.show()
            QTest.qWait(190)
            for c,n in [(v.mode,'显示模式'),(v.time_mode,'时间格式'),(raw.tabs.currentWidget().mode,'普通发送模式'),(db.tabs.currentWidget().mode,'DBC发送模式'),(w.engine.tools.diag.addr,'诊断寻址'),(w.engine.lab.speed,'回放倍速'),(w.engine.kind,'分析帧型'),(w.engine.fontsize,'分析字号')]:combo_check(c,n)
            assert not w.engine.theme.isVisible() and w.engine.dark==w.ini.value('dark',False,type=bool);menu_check(v.actions.menu(),'视图操作');menu_check(w.menus[3],'发送数据');menu_check(w.menus[4],'高级功能');menu_check(w.menus[5],'工具集合');menu_check(w.menus[6],'设置')
            c=QComboBox(w);c.setEditable(True);c.addItems(['P','R','N','D']);c.show();combo_check(c,'可编辑枚举');c.showPopup();QTest.qWait(35);QTest.keyClick(c.view(),Qt.Key_Down);QTest.keyClick(c.view(),Qt.Key_Return);QTest.qWait(45);assert c.currentText()=='R',c.currentText();print('commit OK')
            for dlg in [db,raw,u,r]:dlg.close()
        w.close();print('total' ,len(tot),'errors',errors)
        if not baseline:
            for label,a,b,c,ix,hi in tot:
                assert ix==1 and hi==0 and a[0][0]!=a[1][0] and b[0][0]!=b[1][0] and a[0][0]==b[1][0]==c[0][0] and a[1][0]==b[0][0]==c[1][0],label
            assert not errors
if __name__=='__main__':
    app=QApplication([]);app.setStyle('Fusion');run()

