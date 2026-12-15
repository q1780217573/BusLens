from beta import *
from display import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent
import traceback
app=QApplication([]);app.setStyle('Fusion');errors=[]
def error(*x):errors.append(str(x[1]));traceback.print_exception(*x)
sys.excepthook=error
pics=ROOT.parents[1]/'图片/BusLens/V4.0.0'
with tempfile.TemporaryDirectory(dir=HOME) as temp:
    w=Desktop(Path(temp));w.setAttribute(Qt.WA_DontShowOnScreen);w.resize(1024,680);w.show();w.demo();QTest.qWait(250);m=w.display
    def test():
        dlg=app.activeModalWidget();boxes=dlg.findChildren(QSpinBox);boxes[0].setValue(125);boxes[2].setValue(18);dlg.findChildren(QCheckBox)[1].setChecked(True);QTest.qWait(230);dlg.grab().save(str(pics/'显示设置.png'));dlg.accept()
    QTimer.singleShot(180,test);m.edit();QTest.qWait(300);print(w.property('hexPx'),w.size());assert w.property('hexPx')==22;w.grab().save(str(pics/'大字模式.png'));w.engine.example();d=Sender(w,True);d.setAttribute(Qt.WA_DontShowOnScreen);d.show();d.resize(950,600);QTest.qWait(300);d.tabs.currentWidget().insert(0);d.grab().save(str(pics/'小屏发送.png'));print('scroll',d._dpi_scroll.horizontalScrollBar().maximum(),d._dpi_scroll.verticalScrollBar().maximum());d.close();w.close();assert not errors
