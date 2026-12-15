from pathlib import Path
import tempfile,shutil,os,sys,time
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from can.interfaces.pcan import basic as b
from ui.workbench import Window
from ui.channels import Config
from core.channels import Device,Profile,Session
class Stub:
    def __init__(self):self.open=False;self.busy=False;self.listen=0
    def GetValue(self,h,key):return 0,(self.listen if key==b.PCAN_LISTEN_ONLY else 2 if self.busy else 1)
    def SetValue(self,h,key,x):self.listen=x;return 0
    def Initialize(self,h,value):self.open=True;self.btr=value.value;return 0
    def InitializeFD(self,h,value):self.open=True;self.btr=value;return 0
    def WriteFD(self,h,msg):self.tx=(msg.ID,msg.DLC,msg.MSGTYPE,bytes(msg.DATA));return 0
    def Uninitialize(self,h):self.open=False;return 0
    def Read(self,h):
        a=b.TPCANMsg();a.ID=0x123;a.LEN=2;a.DATA[0]=7;return 0,a,b.TPCANTimestamp()
    def ReadFD(self,h):
        a=b.TPCANMsgFD();a.ID=0x123;a.DLC=15;a.MSGTYPE=14;return 0,a,b.TPCANTimestampFD(12345)
api=Stub();dev=Device(Profile(),api);assert api.open and api.listen==1 and api.btr==0x1c;assert dev.read(2).data==bytes([7,0]);dev.close();assert not api.open
dev=Device(Profile(fd=True,passive=False),api);f=dev.read(1);assert f.fd and f.ext and f.brs and len(f.data)==64 and not api.listen and b'data_tseg1=' in api.btr;
from core.logs import Frame
dev.write_one(Frame(0,0x200,bytes(48),fd=True,brs=True,rx=False));assert api.tx[:3]==(512,14,12);dev.close();api.busy=True
try:Device(Profile(),api);raise AssertionError()
except OSError:pass
print('driver stub OK')
app=QApplication([]);root=Path.cwd();data=root.parents[1]/'数据/BusLens';pics=root.parents[1]/'图片/BusLens';pics.mkdir(exist_ok=True);scale=os.getenv('QT_SCALE_FACTOR','1')
with tempfile.TemporaryDirectory(dir=data) as tmp:
    r=Path(tmp);shutil.copytree(root/'样例',r/'样例');shutil.copy2(root/'app.ico',r)
    w=Window(r);w.setAttribute(Qt.WA_DontShowOnScreen);w.resize(1440,900);w.show();w.standard();c=w.channels;assert not c.sessions
    def shot(widget,key):
        app.processEvents();assert widget.grab().save(str(pics/f'V4.0.0-配置-{key}-{scale}.png'))
    from unittest.mock import patch
    w.example()
    class TestSource:
        def __init__(self,p):pass
        def read(self,idx):
            time.sleep(.018);return Frame(time.time(),532,bytes(8),channel=idx)
        def close(self):pass
    c.info={'PCAN_PCIBUS1':(1,True),'PCAN_PCIBUS2':(1,True)}
    with patch('ui.channels.Session',side_effect=lambda p,i:Session(p,i,TestSource)):
        c.start(Profile('PCAN_PCIBUS1'));c.start(Profile('PCAN_PCIBUS2',dbc=str(r/'样例/工程验证.dbc')));QTest.qWait(400);c.pump();assert len(c.live)==2 and c.preview.store.rows
        c.lock.setChecked(True);old=c.monitor.count;before=list(c.live.values())[0][1];QTest.qWait(180);c.pump();assert c.monitor.count>old and list(c.live.values())[0][1]==before;c.lock.setChecked(False);c.pump();c.filter.setCurrentIndex(1);assert len(c.keys)==1
        c.disconnect('PCAN_PCIBUS1');assert c.sessions['PCAN_PCIBUS2'].ready;c.stop_all();assert not c.sessions;w.close();print('two test sources, freeze, filter, independent disconnect OK')
