from beta import *
from display import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent
import traceback,tempfile
app=QApplication([]);app.setStyle('Fusion');errors=[]
def error(*x):
    if len(errors)<3:traceback.print_exception(*x)
    errors.append(str(x[1]))
sys.excepthook=error
pics=ROOT.parents[1]/'图片/BusLens/V4.0.0';pics.mkdir(exist_ok=True,parents=True);HOME.mkdir(exist_ok=True,parents=True)
with tempfile.TemporaryDirectory(dir=HOME) as td:
    w=Desktop(Path(td));w.resize(1120,700);w.setAttribute(Qt.WA_ShowWithoutActivating);w.show();w.demo();ss=app.screens();a,b=ss[:2];v=w.views['view1'].widget();grid=v.grid;mgr=w.display
    for scr,z in [(a,100),(b,125),(a,100),(b,125)]:
        w.move(scr.availableGeometry().topLeft()+QPoint(36,48));QTest.qWait(430);assert w.screen()==scr,(w.screen().name(),scr.name());key=mgr.key(scr)
        if not w.ini.contains(key):mgr.change(w,z);QTest.qWait(240)
        print(scr.name(),w.devicePixelRatioF(),w.property('hexPx'),v.count,grid.verticalHeader().defaultSectionSize(),step(grid),grid.columnWidth(3),w.frameGeometry());assert w.property('hexPx')==round(13*z/100) and v.count and grid.columnWidth(3)>=step(grid)*8
        assert w.grab().save(str(pics/f'跨屏_{scr.name()}.png'))
    QTest.keyClick(w,Qt.Key_Plus,Qt.ControlModifier);QTest.qWait(170);assert mgr.prefs(b)['zoom']==135;QTest.keyClick(w,Qt.Key_0,Qt.ControlModifier);QTest.qWait(170);assert mgr.prefs(b)['zoom']==100
    def preview():
        dlg=app.activeModalWidget();boxes=dlg.findChildren(QSpinBox);print('dialog',len(boxes));boxes[0].setValue(150);QTimer.singleShot(250,dlg.reject)
    QTimer.singleShot(120,preview);mgr.edit();QTest.qWait(200);assert mgr.prefs(b)['zoom']==100 and w.property('hexPx')==13
    w.engine.example();ds=[Sender(w,False),Sender(w,True),w.engine.tools.windows['uds'],w.engine.tools.windows['replay'],w.engine];w.sends={False:ds[0],True:ds[1]}
    for d in ds:d.setAttribute(Qt.WA_DontShowOnScreen);d.show()
    QTest.qWait(260);screens=[(1024,768),(1280,720),(1280,800),(1280,1024),(1366,768),(1600,900),(1920,1080),(2560,1600),(3840,2160)];bad=[]
    for width,height in screens:
        for zoom in [100,125,150,200]:
            for win in [w]+ds:
                s=win.screen();area=QRect(s.availableGeometry().topLeft(),QSize(width,height-48));mgr.preview=screen_id(s),dict(DEFAULT,zoom=zoom);win._dpi_key=None;mgr.apply(win,area);win.layout().activate();clamp(win,area);r=win.frameGeometry()
                if not area.contains(r):print([(x.objectName(),x.minimumSizeHint().toTuple()) for x in win.findChildren(QWidget,options=Qt.FindDirectChildrenOnly) if x.isVisible()]);bad.append((type(win).__name__,win.minimumSizeHint().toTuple(),win.minimumSize().toTuple(),width,height,zoom,r.width(),r.height()))
    mgr.preview=None;print('overflow',len(bad),bad[:6]);print('errors',len(errors));w.close();assert not errors and not bad
print('DPI PASS')

