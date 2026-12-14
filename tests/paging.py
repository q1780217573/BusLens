from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from ui.workbench import Window
import time
app=QApplication([]);w=Window(Path.cwd());w.setAttribute(Qt.WA_DontShowOnScreen);w.show();app.processEvents();errors=[];w.error=errors.append
for suffix in ('blf','trc'):
    t=time.perf_counter();w.run_job(Path('../../数据/BusLens/百万帧.'+suffix));assert w.job.wait(5000);app.processEvents();w.grab();print(suffix,'first1000_ms',round((time.perf_counter()-t)*1000));assert len(w.frames)==1000 and w.more and int.from_bytes(w.frames[-1].data,'little')==999
    w.jump(1);assert w.job.wait(5000);app.processEvents();assert int.from_bytes(w.frames[0].data,'little')==1000
    w.filter_log.setText('tx');w.jump(0);assert w.job.wait(5000);app.processEvents();assert len(w.frames)==1000 and all(not a.rx for a in w.frames)
assert not errors;w.close();print('page/filter OK')
