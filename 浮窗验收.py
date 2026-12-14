from beta import *
from display import *
from PySide6.QtTest import QTest
import traceback
app=QApplication([]);app.setStyle('Fusion');errors=[]
def err(*x):errors.append(str(x[1]));traceback.print_exception(*x)
sys.excepthook=err
s1,s2=app.screens()[:2]
with tempfile.TemporaryDirectory(dir=HOME) as td:
    td=Path(td);w=Desktop(td);w.setAttribute(Qt.WA_ShowWithoutActivating);w.resize(1120,720);w.show();w.move(s1.availableGeometry().topLeft()+QPoint(70,80));QTest.qWait(240);w.demo();m=w.display;m.store(s1,dict(DEFAULT,hex=14));m.store(s2,dict(DEFAULT,hex=19));d=w.views['view1'];d.setFloating(True);d.resize(940,420);d.move(s2.availableGeometry().topLeft()+QPoint(180,170));QTest.qWait(700);print('float',d.screen().name(),d.property('hexPx'),w.property('hexPx'),step(d.widget().grid));assert d.screen()==s2 and d.property('hexPx')==19 and w.property('hexPx')==14
    d.setFloating(False);QTest.qWait(400);print('redock',d.widget().window()==w,data_font(d.widget().grid).pixelSize());assert d.widget().window()==w and data_font(d.widget().grid).pixelSize()==14 and not d.styleSheet();assert d.widget().count>0
    dlg=Sender(w,False);dlg.setAttribute(Qt.WA_ShowWithoutActivating);dlg.show();dlg.move(s2.availableGeometry().topLeft()+QPoint(46,60));QTest.qWait(550);assert dlg.property('hexPx')==19;dlg.move(s1.availableGeometry().topLeft()+QPoint(30,60));QTest.qWait(500);assert dlg.property('hexPx')==14;dlg.close();w.close();app.processEvents();r=Desktop(td);assert r.display.prefs(s1)['hex']==14 and r.display.prefs(s2)['hex']==19;r.close();assert not errors,errors;print('FLOAT PASS')
