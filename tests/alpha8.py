from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys,shutil,time
from queue import Queue,Empty
from threading import Event
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from core.channels import Profile,Session
from core.logs import Frame,read
from core.diagnostics import query,describe
from ui.workbench import Window
root=Path.cwd();pics=root.parents[1]/'图片/BusLens';out=root.parents[1]/'数据/BusLens';app=QApplication([]);errors=[];sys.excepthook=lambda c,e,t:(sys.__excepthook__(c,e,t),errors.append(str(e)))
class Fake:
    def __init__(self,p):self.q=Queue();self.sent=[];self.reply='ok'
    def read(self,idx):
        try:return Frame(time.time(),0x705,self.q.get_nowait(),channel=idx)
        except Empty:return None
    def write_one(self,f):
        self.sent.append(f)
        if f.aid!=0x704:return
        if self.reply=='no':return
        if self.reply=='negative':self.q.put(bytes.fromhex('037F2231'));return
        if f.data[0]==48:self.q.put(bytes.fromhex('214445464748494A' if self.reply=='ok' else '224445464748494A'));return
        self.q.put(bytes.fromhex('037F2278'));self.q.put(bytes.fromhex('100D62F190414243'))
    def close(self):pass
with TemporaryDirectory(dir=out) as tmp:
    r=Path(tmp);shutil.copytree(root/'样例',r/'样例');shutil.copy2(root/'app.ico',r)
    w=Window(r);w.error=errors.append;w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.example();w.group.button(5).click();app.processEvents();c=w.channels;t=w.tools
    for dlg in t.windows.values():dlg.setAttribute(Qt.WA_DontShowOnScreen)
    for k,a in zip(t.windows,[a for a in t.menu.actions() if not a.isSeparator()]):
        a.trigger();app.processEvents();dlg=t.windows[k];assert dlg.isVisible() and not dlg.isModal() and w.pages.currentWidget()==c
        if k=='raw':t.raw_snapshot();dlg.body.add()
        if k=='dbc':w.sender.snapshot();dlg.body.add()
        if k=='uds':
            u=t.diag
            from ui.legacy_fields import SERVICES
            for _,name,code,fields in SERVICES:
                u.tree.setCurrentItem(u.items_by_code[code]);app.processEvents();assert list(u.controls)==[f[0] for f in fields]
            u.tree.setCurrentItem(u.items_by_code[34]);u.add();assert u.requests.columnCount()==6 and u.requests.item(0,3).text()=='704'
        if k=='dbc':
            d=dlg.body;d.insert(d.keys.index((532,False)));assert len(d.frames)==1;assert [g.columnCount() for g in [d.messages,d.grid,d.signals]]==[5,7,11]
            d.signals.item(0,3).setText('50');assert d.frames[0].data[:2]==bytes([244,1]);assert d.grid.item(0,4).text().startswith('F4 01')
        app.processEvents();print(k,dlg.width(),dlg.height())
        a.trigger();app.processEvents();assert t.windows[k] is dlg
        assert dlg.grab().save(str(pics/('V4.0.0-'+k+'.png')));dlg.close()
    w.grab().save(str(pics/'V4.0.0-通道.png'));print('four offline nonmodal singleton windows OK')
    d.save_csv(r/'legacy.csv');d.clear();d.import_csv(r/'legacy.csv');assert d.frames[0].data[:2]==bytes([244,1]);print('DBC export/reload OK')
    raw=t.open('raw').body;raw.save_csv(r/'raw.csv');raw.clear();raw.import_csv(r/'raw.csv');assert len(raw.frames)==1
    dbc=t.open('dbc').body;(r/'old.csv').write_text('ID,名称,间隔ms,启用,信号值\n0x123,Std,50,1,Signed=50\n',encoding='utf8');dbc.import_csv(r/'old.csv');assert len(dbc.frames)==2;print('CSV snapshot and old DBC import OK')
    w.lab.path=r/'样例/混合.trc';w.lab.replay();w.lab.origin-=1;w.lab.tick();assert w.lab.played==3 and not w.lab.play
    p=Profile('PCAN_PCIBUS1',passive=False);api=Fake(p);s=Session(p,1,lambda p:api);c.sessions[p.channel]=s;c.sources[1]=s;s.start();QTest.qWait(70);assert s.ready
    with patch('ui.tools_tx.ask',return_value=True):
        c.begin_record(r/'live.blf');c.lock.setChecked(True)
        raw.editor.targets();raw.editor.target.setCurrentIndex(1);raw.start();QTest.qWait(300);assert len(api.sent)==1 and not s.owner,raw.status.text()
        dbc.editor.targets();dbc.editor.target.setCurrentIndex(1);dbc.mode.setCurrentIndex(1);dbc.start();QTest.qWait(350);assert len(api.sent)==3 and not s.owner
        u=t.open('uds').body;u.tx.setText('704');u.rx.setText('705');u.targets();u.target.setCurrentIndex(1);u.start(True);QTest.qWait(500);assert u.records and u.records[0][5]=='通过' and u.records[0][-1].endswith('ABCDEFGHIJ'),u.records
        assert not s.owner and s.listener is None
        for opt in ['negative','bad','no']:
            api.reply=opt;u.ms.setValue(100);u.start(False);QTest.qWait(400);assert u.records[-1][5]=='失败' and not s.owner
        assert len(u.records)==4;print('list + UDS positive, pending, negative, bad sequence, timeout OK')
        assert describe(bytes.fromhex('1901FF'),bytes.fromhex('5901FF010012'))[1].endswith('18')
        c.pump();assert any(not a.rx for a in c.monitor.recent)
        raw.loop.setChecked(True);raw.start();QTest.qWait(80);raw.window().close();QTest.qWait(90);n=len(api.sent);QTest.qWait(230);assert len(api.sent)==n and not s.owner
    c.stop_all();assert not c.record and len(list(read(r/'live.blf')))>=6;w.close();app.processEvents();assert not errors,errors
print('PASS')

