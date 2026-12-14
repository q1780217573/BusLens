from pathlib import Path
import sys,time,os,tempfile
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from ui.workbench import Window
from core.logs import read
root=Path.cwd();out=root.parents[1]/'数据/BusLens';app=QApplication([]);w=Window(root);w.example();errors=[];w.error=errors.append
w.setAttribute(Qt.WA_DontShowOnScreen);w.resize(1440,900);w.show();w.standard();app.processEvents()
for i,key in [(1,'浅色'),(2,'深色')]:
    w.theme.setCurrentIndex(i);app.processEvents();assert w.grab().save(str(out/('Alpha6'+key+os.environ.get('QT_SCALE_FACTOR','1')+'.png')))
print('Qt',app.platformName(),'DPR',w.devicePixelRatio(),'table',w.table.viewport().size(),flush=True)
w.tree.expandAll();assert w.tree.topLevelItemCount()==5
w.signal_query.setText('engine');assert w.table.isRowHidden(0) and not w.table.isRowHidden(1);w.signal_query.clear()
w.lab.watch();w.sender.snapshot();w.sender.table.item(0,1).setText('50');assert w.sender.frame.data[:2]==bytes([244,1])
with tempfile.TemporaryDirectory(dir=out) as tmp:
    f=Path(tmp)/'test.blf';w.lab.begin(f)
    w.run_job(root/'样例/混合.trc');assert w.job.wait(5000);app.processEvents();assert len(w.frames)==3
    w.loggrid.selectRow(0);app.processEvents();assert 'VehicleSpeed' in w.quick.text(),w.quick.text()
    w.lab.replay();w.lab.origin-=2;w.lab.tick();w.lab.finish();assert w.monitor.count==3 and len(list(read(f)))==3
    w.run_job(root/'样例/混合.trc',Path(tmp)/'new.blf');assert w.job.wait(5000);app.processEvents();assert '3' in w.info.text() and not errors,errors
w.theme.setCurrentIndex(0);w.pages.setCurrentIndex(0);w.inspector.setCurrentIndex(0);w.close();app.processEvents();print('GUI checks OK')
