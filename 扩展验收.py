from beta import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent
from unittest.mock import patch
from core.volumes import Volumes
from core.logs import read
from ui.channels import Config
from core.channels import Profile
import traceback
app=QApplication([]);app.setStyle('Fusion');errors=[]
def err(*x):errors.append(str(x[1]));traceback.print_exception(*x)
sys.excepthook=err
with tempfile.TemporaryDirectory(dir=HOME) as tmp:
    td=Path(tmp);w=Desktop(td);w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.engine.setAttribute(Qt.WA_DontShowOnScreen);w.engine.example();w.bus.timer.stop();c=w.ch
    with patch('ui.channels.available',return_value=[('PCAN_PCIBUS1',1,True),('PCAN_PCIBUS2',1,True)]):
        w.scan();c.preferred='PCAN_PCIBUS2';dlg=Config(w.engine,c);assert dlg.channel.currentData()=='PCAN_PCIBUS2';assert dlg.profile().passive and not c.sessions;dlg.close()
    for size in [(1366,768),(1920,1080),(2560,1600)]:
        w.resize(*size);w.demo();w.bus.tick();QTest.qWait(160);assert w.width()<=size[0] and w.height()<=size[1];assert all(v.widget().grid.width()>400 for v in w.views.values());print('layout',size,w.device.width())
    a,b=[d.widget() for d in w.views.values()];a.clear();b.clear();a.query.setText('123,200-220');frames=[Frame(1,291,bytes(8),ext,fd,rx) for ext in [True,False] for fd in [True,False] for rx in [True,False]];w.bus.send('PCAN_TEST',frames,w.engine.db);a.render();assert len(a.snapshot)==8;a.pause.click();w.bus.send('PCAN_TEST',[Frame(2,532,bytes(8))],w.engine.db);a.render();assert len(a.snapshot)==8;a.pause.click();a.render();assert len(a.snapshot)==9;a.clear();assert b.count==9
    a.reset_filter();a.mode.setCurrentIndex(1);w.bus.send('TEST',frames*120,w.engine.db);a.render();assert len(a.snapshot)==800;assert a.count==960;a.grid.setColumnWidth(3,555);a.time_mode.setCurrentIndex(1)
    lab=w.engine.lab;lab.path=ROOT/'样例/混合.trc';lab.step.setValue(1);lab.chan.setValue(7);lab.only.setText('214');lab.advance();assert lab.played==1 and lab.held;w.bus.flush();assert '回放 CH7' in w.bus.sources;lab.step.setValue(2);lab.advance();assert lab.played==1 and not lab.play
    for mode in (1,2,3):
        sink=Volumes(td/f'vol{mode}.blf',mode,2)
        for i in range(5):
            if i==2 and mode==2:sink.start-=3
            sink.on_message_received(Frame(time.time(),532,bytes([i])*8).message())
        sink.stop();assert [a.data[0] for p in sink.paths for a in read(p)]==list(range(5));assert len(sink.paths)==[0,3,2,1][mode];print('volumes',mode,len(sink.paths))
    w.stop();w.close();app.processEvents();w=Desktop(td);a=w.views['view1'].widget();assert a.grid.columnWidth(3)==555 and a.time_mode.currentIndex()==1;w.close();assert not errors,errors;print('EXTENDED PASS')
