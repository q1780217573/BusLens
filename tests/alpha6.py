from pathlib import Path
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from ui.workbench import Window
from ui.channels import Config
from core.logs import read,Frame
from core.channels import Device,Profile
from unittest.mock import patch
from tempfile import TemporaryDirectory
import sys,shutil
app=QApplication([]);root=Path.cwd();out=root.parents[1]/'数据/BusLens';pic=root.parents[1]/'图片/BusLens';errors=[];sys.excepthook=lambda c,e,b:(sys.__excepthook__(c,e,b),errors.append(str(e)))
with TemporaryDirectory(dir=out) as t:
    r=Path(t);shutil.copytree(root/'样例',r/'样例');shutil.copy2('app.ico',r);w=Window(r);w.setAttribute(Qt.WA_DontShowOnScreen);w.error=errors.append;w.show();app.processEvents();w.resize(1440,900);c=w.channels;assert not c.choose.count() and not c.sessions
    def shot(x,name):
        app.processEvents();assert x.grab().save(str(pic/('Alpha8-'+name+'.png')));print(name,x.width(),x.height())
    with patch('ui.channels.available',return_value=[]):
        dlg=Config(w,c);assert not dlg.ok.isEnabled() and not dlg.channel.count();dlg.close()
    with patch('ui.channels.available',return_value=[('PCAN_PCIBUS1',1,True),('PCAN_PCIBUS2',2,False)]):
        dlg=Config(w,c);dlg.setAttribute(Qt.WA_DontShowOnScreen);dlg.show();dlg.fd.setChecked(True);assert dlg.ok.isEnabled();shot(dlg,'配置测试');dlg.channel.setCurrentIndex(1);assert not dlg.connect_btn.isEnabled();dlg.close()
    w.tools.windows['raw'].setAttribute(Qt.WA_DontShowOnScreen);w.tools.open('raw');q=w.tools.raw;assert q.isVisible();q.ident.setText('0x123');q.text.setPlainText('11 22');copies=[];w.workspace.write=copies.append;q.copy(True);assert copies[-1]=='0x123 11 22'
    w.example();w.tools.windows['dbc'].setAttribute(Qt.WA_DontShowOnScreen);d=w.tools.open('dbc').body;d.snapshot();d.signals.item(0,3).setText('50');d.copy_data(False);assert copies[-1]=='F4 01 DC 05 03 01 8A 2F',copies;assert not w.sender.send.isEnabled();d.clear();shot(w,'发送')
    w.workspace.reveal();w.run_job(r/'样例/混合.trc');assert w.job.wait(5000);app.processEvents();shot(w,'分析')
    if len(sys.argv)>1:
        path=Path(sys.argv[1]);file=path.parent/'工位3-7V唤醒失败2.trc';assert w.load(path);events=[];frames=list(read(file,events));assert len(events)==8 and len(frames)==27797
        for query in ('200','0x200','0200'):
            w.run_job(file);assert w.job.wait(5000);app.processEvents();w.filter_log.setText(query);w.jump(0);assert w.job.wait(5000);app.processEvents();assert len(w.frames)==997 and all(a.aid==512 for a in w.frames) and len(w.rows)==24 and len(w.events)==8,errors
            print(query,len(w.frames),len(w.rows),w.events[0][0],w.events[-1][0]);assert w.frames==[a for a in frames if a.aid==512]
        w.tools.windows['dbc'].setAttribute(Qt.WA_DontShowOnScreen);d=w.tools.open('dbc').body;d.snapshot();d.copy_data(False);assert copies[-1]==w.data.hex(' ').upper() and w.sender.frame.fd and len(w.sender.frame.data)==48;assert d.messages.rowCount()==21 and d.signals.rowCount()==24
    w.close();app.processEvents();assert not errors,errors
print('PASS')
