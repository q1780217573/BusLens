from core.channels import Device,Session,Profile
from core.presets import PRESETS,preset,describe
from core.pcan_api import ScalarAPI
from can.interfaces.pcan import basic as b
from ui.channels import Config
from beta import Desktop,HOME,ROOT
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import time,sys,traceback,ctypes

class Fake:
    def __init__(self,rc=0):self.rc=rc;self.calls=[];self.seq=[];self.open=False;self.mode=0;self.state=1;self.features=1;self.override=None
    def GetValue(self,h,k):
        if k==b.PCAN_CHANNEL_CONDITION:return 0,self.state
        if k==b.PCAN_CHANNEL_FEATURES:return 0,self.features
        if k==b.PCAN_LISTEN_ONLY:return 0,self.override if self.override is not None else self.mode
        raise AssertionError(k)
    def SetValue(self,h,k,value):self.calls.append('Set');self.mode=value;return 0
    def InitializeFD(self,h,text):self.calls.append('FD');self.config=text.decode();self.open=not self.rc;return self.rc
    def Initialize(self,h,rate):self.calls.append('CAN');self.open=not self.rc;return self.rc
    def Uninitialize(self,h):self.open=False;self.calls.append('close');return 0
    def ReadFD(self,h):
        if self.seq:return self.seq.pop(0)
        return 32,b.TPCANMsgFD(),b.TPCANTimestampFD(1)
    def GetErrorText(self,code,lang):return 0,b'test reason'


def check(pics=None):
    errors=[];old=sys.excepthook
    def err(*x):errors.append(str(x[1]));traceback.print_exception(*x)
    sys.excepthook=err;HOME.mkdir(exist_ok=True,parents=True)
    class FakeDLL:
        def CAN_SetValue(self,h,k,buf,size):
            assert size==4 and ctypes.cast(buf,ctypes.POINTER(ctypes.c_uint32)).contents.value==1;return 0
        def CAN_GetValue(self,h,k,buf,size):
            assert size==4;ctypes.cast(buf,ctypes.POINTER(ctypes.c_uint32)).contents.value=1;return 0
    f=Fake();f._PCANBasic__m_dllBasic=FakeDLL();a=ScalarAPI(f);assert a.SetValue(65,b.PCAN_LISTEN_ONLY,1)==0 and a.GetValue(65,b.PCAN_LISTEN_ONLY)==(0,1)
    with TemporaryDirectory(dir=HOME) as tmp:
        w=Desktop(Path(tmp));w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.engine.setAttribute(Qt.WA_DontShowOnScreen);w.engine.error=errors.append;c=w.ch;key='PCAN_PCIBUS1';c.preferred=key
        with patch('ui.channels.available',return_value=[(f'PCAN_PCIBUS{i}',1,True) for i in range(1,5)]):
            w.scan();dlg=Config(w.engine,c);dlg.setAttribute(Qt.WA_ShowWithoutActivating);dlg.setAttribute(Qt.WA_DontShowOnScreen,not bool(pics));dlg.show();dlg.alias.setText('左侧测试');dlg.dbc.setText('example.dbc');assert dlg.channel.currentData()==key
            for i,(_,n,d) in enumerate(PRESETS,1):
                dlg.combo.activated.emit(i);p=dlg.profile();timing,parts=p.timing();assert p.alias=='左侧测试' and p.dbc=='example.dbc' and p.channel==key and p.passive and p.fd==bool(d) and dlg.ok.isEnabled() and not c.sessions;assert parts[0]['actual_bitrate']==n and (not d or parts[1]['actual_bitrate']==d);api=Fake();dev=Device(p,api);assert api.mode and api.open;dev.close()
            dlg.combo.activated.emit(1);dlg.dbc.clear();p=dlg.profile();assert p.nominal==(500000,81.25,1,True,10,12,3) and p.data==(2000000,80,1,True,4,7,2);QTest.qWait(140)
            if pics:
                QTest.qWait(450);print('dialog',dlg.isVisible(),dlg.combo.isVisible(),dlg.combo.geometry(),dlg.geometry());assert dlg.grab().save(str(pics/'通道预设复核.png'))
                assert dlg.combo.isVisible() and dlg.connect_btn.isVisible()
            for j,box in enumerate(dlg.rates):
                for i in range(1,box.count()):
                    dlg.combo.activated.emit(1);box.activated.emit(i);assert dlg.profile().timing()[1][j]['actual_bitrate']==box.itemData(i)
            dlg.combo.activated.emit(1);dlg.fd.setChecked(False);assert dlg.profile().timing()[1][0]['actual_bitrate']==500000;dlg.close();c.profiles[key]=p
            stub=Fake(b.PCAN_ERROR_ILLPARAMVAL);s=Session(p,1,lambda p:Device(p,stub));c.sessions[key]=s;c.sources[1]=s;s.start();s.worker.join(1);w.update_devices();assert not s.ready and 'InitializeFD' in s.error and '0x00008000' in s.error and 'test reason' in s.error and w.physical[key][1].isEnabled();assert '0x00008000' in w.report_text();assert not stub.open;assert c.disconnect(key);assert '上次异常' in w.report_text();print('11 presets + individual rates + failed session cleanup OK')
            stub=Fake();a=b.TPCANMsgFD();a.MSGTYPE=4;a.ID=532;a.DLC=8;status=b.TPCANMsgFD();status.MSGTYPE=128;status.DATA[3]=4;error=b.TPCANMsgFD();error.MSGTYPE=64
            stub.seq=[(4,status,1),(0,status,2),(0,error,3),(64,a,4),(0,a,5)];s=Session(p,2,lambda p:Device(p,stub));c.sessions[key]=s;c.sources[2]=s;s.start();QTest.qWait(80);w.update_devices();assert s.ready and s.events==4 and s.driver_overruns==1 and s.rx==1 and not s.warning and not s.error;assert 'data_brp=4' in stub.config and 'nom_brp=10' in stub.config;stub.seq=[(16,a,6)];s.worker.join(1);w.update_devices();assert not stub.open and not s.ready and 'BUSOFF' in s.error and '接收失败' in s.error;assert c.disconnect(key);print('4 warning events, valid FD payload, BUSOFF and cleanup OK')
            for field,value in [('override',0),('state',2),('features',0),('rc',b.PCAN_ERROR_CAUTION)]:
                fake=Fake();setattr(fake,field,value)
                try:Device(p,fake);raise AssertionError(field)
                except OSError:pass
                assert not fake.open
                if field=='override':assert 'close' in fake.calls
                if field=='state':assert not fake.calls
            w.close();QApplication.processEvents();assert not errors,errors
    sys.excepthook=old;return True

if __name__=='__main__':
    app=QApplication([]);app.setStyle('Fusion');pics=ROOT.parents[1]/'图片/BusLens/V4.0.0';pics.mkdir(parents=True,exist_ok=True);check(pics);print('PASS')
