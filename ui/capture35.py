from PySide6.QtWidgets import *
from PySide6.QtCore import *
from collections import deque
from pathlib import Path
from core.monitor import Recorder
from core.logs import TYPES
from dataclasses import replace
import csv,time,shutil,can,os,re

def normalize(src,f):
    m=re.fullmatch(r'PCAN_(?:PCIBUS|USBBUS|LANBUS)([0-9]+)',src)
    return replace(f,channel=int(m[1])-1) if m and int(m[1]) else f

class Stream:
    def __init__(self,path,mode=0,threshold=0):
        self.path=Path(path);self.mode=mode;self.limit=threshold;self.parts=[];self.out=self.log=None;self.n=0;self.t0=0;self.size=0;self.failure='';self.channel_src={}
        if self.path.exists():raise FileExistsError('请指定新文件，不覆盖原日志')
        if self.path.suffix.lower() not in ('.blf','.trc','.asc','.csv'):raise ValueError('需要 BLF、TRC、ASC 或 CSV 扩展名')
    def close(self):
        if self.log:self.log.stop();self.log=None
        if self.out and not self.out.closed:self.out.close()
        self.out=None
    def create(self,a):
        p=self.path if not self.parts else self.path.with_stem(self.path.stem+'_%04d'%(len(self.parts)+1));self.ext=p.suffix.lower();self.t0=a.ts;self.start=a.ts if a.ts>1e8 else 0;self.n=0;self.size=0
        self.out=p.open('xb') if self.ext=='.blf' else p.open('x',encoding='utf-8-sig' if self.ext=='.csv' else 'ascii',newline='');self.parts.append(p)
        if self.ext=='.csv':self.csv=csv.writer(self.out);self.csv.writerow('来源 时间戳 通道 ID 方向 EXT FD BRS ESI RTR 长度 DATA'.split())
        elif self.ext=='.trc':self.out.write(f';$FILEVERSION=2.1\n;$STARTTIME={25569+self.start/86400:.12f}\n;$COLUMNS=N,O,T,B,I,d,R,l,D\n')
        else:self.log=(can.BLFWriter if self.ext=='.blf' else can.ASCWriter)(self.out)
    def __call__(self,item):
        if self.failure:raise OSError(self.failure)
        try:self.push(item[0],normalize(*item))
        except Exception as ex:self.failure=str(ex);raise
    def push(self,src,a):
        if self.path.suffix.lower()!='.csv' and self.channel_src.setdefault(a.channel,src)!=src:raise ValueError('不同设备通道号相同，请使用 CSV 分离来源')
        if self.out and (self.mode==1 and self.n>=self.limit or self.mode==2 and a.ts-self.t0>=self.limit or self.mode==3 and self.size>=self.limit*1048576):self.close()
        if not self.out:self.create(a)
        if self.n%2048==0 and shutil.disk_usage(self.path.parent).free<32*1048576:raise OSError('剩余磁盘空间不足 32 MiB')
        self.n+=1;self.size+=40+len(a.data);dr='Rx' if a.rx else 'Tx'
        if self.ext=='.csv':self.csv.writerow([src,repr(a.ts),a.channel+1,hex(a.aid),dr,int(a.ext),int(a.fd),int(a.brs),int(a.esi),int(a.remote),a.dlc,a.data.hex(' ').upper()])
        elif self.ext=='.trc':
            typ='RR' if a.remote else next(k for k,v in TYPES.items() if v==(a.fd,a.brs,a.esi));ident=f'{a.aid:08X}' if a.ext else f'{a.aid:04X}'
            self.out.write(f"{self.n} {(a.ts-self.start)*1000:.6f} {typ} {a.channel+1} {ident} {dr} - {a.dlc} {a.data.hex(' ').upper()}\n")
        else:self.log.on_message_received(a.message())

class Logs(QObject):
    def __init__(self,s,bar):
        super().__init__(s);self.w=s.w;self.job=None;self.history=deque(maxlen=50000);self.btn=QPushButton('● 录制');self.btn.clicked.connect(self.toggle);bar.addWidget(self.btn);b=QToolButton();b.setText('保存报文');m=QMenu(b);b.setMenu(m);b.setPopupMode(QToolButton.InstantPopup);bar.addWidget(b);m.addAction('保存当前视图…',self.pick);m.addAction('保存缓存历史（最近 5 万帧）…',lambda:self.export(None));m.addAction('打开日志…',self.w.openlog);m.addAction('打开最近保存目录',self.folder);self.last=None
        self.label=QLabel();self.w.statusBar().addPermanentWidget(self.label);self.w.bus.batch.connect(self.batch);self.timer=QTimer(self);self.timer.timeout.connect(self.status);self.timer.start(500)
    def folder(self):
        if self.last:os.startfile(str(self.last.parent))
    def path(self):
        p,typ=QFileDialog.getSaveFileName(self.w,'保存为新日志',time.strftime('BusLens_%Y%m%d_%H%M%S'),'BLF (*.blf);;ASC (*.asc);;TRC 2.1 (*.trc);;CSV (*.csv)')
        if p:return Path(p) if Path(p).suffix else Path(p+typ.split('*')[1][:-1])
    def pick(self):
        vs={d.windowTitle()+' · '+k:d.widget() for k,d in self.w.views.items() if d.widget().kind<2}
        if not vs:return
        name,ok=QInputDialog.getItem(self.w,'保存视图快照','更新模式每个 ID 仅最后一帧；逐帧仅保留窗口缓存',list(vs),0,False)
        if ok:self.export(vs[name])
    def export(self,v):
        items=list(self.history) if v is None else [(k[0],f) for k,f,_ in v.snapshot]
        items=[(src,normalize(src,f)) for src,f in items]
        if not items:return self.w.statusBar().showMessage('没有已缓存的报文',3000)
        p=self.path()
        if not p:return
        try:
            if p.suffix.lower()!='.csv' and len({s for s,f in items})!=len({f.channel for s,f in items}):raise ValueError('不同来源通道编号重叠，请保存 CSV 或按来源筛选')
            st=Stream(p)
            try:
                for item in sorted(items,key=lambda x:x[1].ts):st(item)
            finally:st.close()
            self.last=p;self.w.statusBar().showMessage(f'已保存 {len(items)} 帧 · {p}',7000)
        except Exception as ex:QMessageBox.warning(self.w,'未完成保存',str(ex))
    def batch(self,payload):
        src,frames=payload;self.history.extend((src,f) for f in frames)
        if self.job and src in self.sources and not self.filter_view:
            for f in frames:
                if not self.direction or f.rx==(self.direction==1):self.job.submit((src,f))
    def filtered(self,v,src,f):
        if self.job and self.filter_view is v and src in self.sources:self.job.submit((src,f))
    def toggle(self):
        if self.job:return self.stop()
        w=self.w;hardware=[k for k,s in w.ch.sessions.items() if s.ready and not s.done.is_set()];keys=sorted(set(hardware)|set(w.bus.online)|{k for k in w.bus.sources if k.startswith('回放')})
        if not keys:return w.statusBar().showMessage('请先启动通道、模拟或回放',4000)
        d=QDialog(w);d.setWindowTitle('持续录制 · 不补录历史');l=QFormLayout(d);opts={k:QCheckBox(k) for k in keys}
        for k,b in opts.items():b.setChecked(k in hardware or not hardware);l.addRow(b)
        scope=QComboBox();scope.addItems(['全部收发','仅 Rx','仅 Tx']);views=[x for x in w.views.values() if x.widget().kind<2];scope.addItems(['跟随过滤 · '+x.windowTitle() for x in views]);l.addRow('范围',scope);mode=QComboBox();mode.addItems(['不分卷','帧数','秒','估算 MiB']);n=QSpinBox();n.setRange(1,999999999);n.setValue(1000000);mode.currentIndexChanged.connect(lambda i:n.setValue([1,1000000,600,100][i]));l.addRow('分卷',mode);l.addRow('阈值',n);go=QPushButton('选择文件并录制…');go.clicked.connect(d.accept);l.addRow(go)
        if not d.exec():return
        self.sources={k for k,b in opts.items() if b.isChecked()};self.direction=scope.currentIndex();self.filter_view=views[self.direction-3].widget() if self.direction>=3 else None
        if not self.sources:return
        p=self.path()
        if not p:return
        if len({k.startswith('PCAN_') for k in self.sources})>1 or len({k.startswith('回放') for k in self.sources})>1:
            if p.suffix.lower()!='.csv':return QMessageBox.warning(w,'混合来源','为避免混淆通道编号，请使用 CSV 或选择同一类来源')
        try:self.stream=Stream(p,mode.currentIndex(),n.value());self.job=Recorder(self.stream,50000);self.last=p;self.start=time.monotonic();self.btn.setText('■ 停止录制');self.status()
        except Exception as ex:QMessageBox.warning(w,'无法录制',str(ex))
    def status(self):
        j=self.job
        if not j:return
        if self.filter_view and not any(d.widget() is self.filter_view for d in self.w.views.values()):
            self.stop();self.w.statusBar().showMessage('过滤来源视图已移除，录制停止',6000);return
        if j.failed:return self.stop()
        size=sum(p.stat().st_size for p in self.stream.parts[:] if p.exists());self.label.setText(f'● {int(time.monotonic()-self.start)}s · {j.written}帧 · {size/1048576:.1f}MiB · 丢弃 {j.dropped}')
    def stop(self):
        j,self.job=self.job,None;self.btn.setText('● 录制');self.label.clear()
        try:
            try:j.close()
            finally:self.stream.close()
            self.w.statusBar().showMessage(f'已停止 · {j.written} 帧 · {len(self.stream.parts)} 文件 · '+(str(self.last) if j.written else '没有数据，未创建文件'),9000)
        except Exception as ex:QMessageBox.warning(self.w,'录制不完整',str(ex));return False
        return True
    def before_close(self):
        if not self.job:return True
        return QMessageBox.question(self.w,'正在录制','停止录制并退出？')==QMessageBox.Yes and self.stop()
