"""Offline GUI validation for an explicitly selected DBC, using synthetic bytes only."""
from pathlib import Path
import csv,tempfile,sys,hashlib
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from beta import Desktop,Sender,HOME
from core.logs import Frame
from core.dbc import parse_dbc
from core.precision import hexraw


def run(path):
    errors=[];original=sys.excepthook
    def catch(*args):errors.append(str(args[1]));original(*args)
    sys.excepthook=catch
    HOME.mkdir(exist_ok=True,parents=True);before=hashlib.sha256(path.read_bytes()).digest()
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        td=Path(tmp);w=Desktop(td);w.setAttribute(Qt.WA_DontShowOnScreen);w.show();e=w.engine;e.setAttribute(Qt.WA_DontShowOnScreen);e.error=errors.append;assert e.load(path);db=e.db;assert not db.issues;assert len(db)==e.tree.topLevelItemCount();view=w.views['view2'].widget();view.setdb(path);assert len(view.db)==len(db);d=Sender(w,True);d.setAttribute(Qt.WA_DontShowOnScreen);d.show();t=d.tabs.currentWidget();t.w.install(parse_dbc(path)[0],path);assert len(t.keys)==len(db);expected=[];n=0
        for k,m in db.items():
            if len(m['signals'])!=1:continue
            sig=m['signals'][0];width=sig['length']
            if width<=64 or width!=8*m['dlc'] or sig['factor']!=1 or sig['offset']!=0 or sig['is_signed']:continue
            n+=1;data=bytes(range(m['dlc']));endian='little' if sig['byte_order'] else 'big';v=int.from_bytes(data,endian);f=Frame(n,k[0],data,k[1],True);e.snapshot(k,data);assert e.rows[0][1]==v;assert e.table.store.rows[0][1]==hexraw(sig,v) and str(e.table.store.rows[0][2])==str(v);view.clear();w.bus.send('TEST',[f],db);QTest.qWait(120);view.render();node=view.grid.topLevelItem(0).child(0);assert node.text(1)==hexraw(sig,v) and node.text(2)==str(v)
            t.append(f,100,1,False);i=len(t.frames)-1;t.select(i);assert t.signals.item(0,3).text()==str(v);assert t.signals.item(0,2).text()==hexraw(sig,v)
            for x in (0,1,2**width-1,2**width-2,v):
                t.signals.item(0,3).setText(str(x));assert t.frames[i].data==x.to_bytes(m['dlc'],endian),(n,t.status.text());assert t.signals.item(0,3).text()==str(x)
            for invalid in (str(2**width),'-1','0.01','NaN','Infinity'):
                t.signals.item(0,3).setText(invalid);assert t.frames[i].data==data and t.signals.item(0,3).text()==str(v)
            expected.append((k,data))
        assert n>0;csvpath=td/'test.csv';t.save_csv(csvpath);t.clear();t.import_csv(csvpath);assert [((f.aid,f.ext),f.data) for f in t.frames]==expected
        with csvpath.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f))
        for r in rows:r[7]=''
        plain=td/'decimal.csv'
        with plain.open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
        t.clear();t.import_csv(plain);assert [((f.aid,f.ext),f.data) for f in t.frames]==expected
        assert not w.ch.sessions and not errors,errors;d.close();w.close();QApplication.processEvents();sys.excepthook=original;assert hashlib.sha256(path.read_bytes()).digest()==before;return len(db),sum(len(m['signals']) for m in db.values()),n
