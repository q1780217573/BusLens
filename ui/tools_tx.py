"""Non-modal channel tools. No implicit hardware selection or automatic restart."""
from pathlib import Path
import time,csv
from threading import Event
from queue import Empty
from PySide6.QtCore import Qt,QTimer,QThread,Signal
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QTableWidget,QTableWidgetItem,QComboBox,QMenu,QPlainTextEdit,QLineEdit,QDialog,QSpinBox,QFileDialog,QMessageBox,QHeaderView,QCheckBox,QSplitter,QToolButton)
from core.diagnostics import query,validate
from core.logs import Frame,read
from core.codec import pack_message,decode_message
from .channels import row
from .composer import Composer
from .widgets import Grid


def ask(parent,title,text):
    return QMessageBox.question(parent,title,text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes

def spin(low,high,x):
    w=QSpinBox();w.setRange(low,high);w.setValue(x);return w

class Popup(QDialog):
    def __init__(self,w,title,body,size):
        super().__init__(w,Qt.Window);self.w=w;self.body=body;self.setWindowTitle('BusLens   /   '+title);self.resize(*size);self.setModal(False)
        layout=QVBoxLayout(self);layout.setContentsMargins(10,10,10,10);layout.addWidget(body)
    def hideEvent(self,e):
        self.body.stop()
        if self.body is self.w.lab:self.body.finish()
        if hasattr(self.body,'saving'):self.body.saving(False);self.body.live.setChecked(False)
        super().hideEvent(e)

class Tasks(QWidget):
    def __init__(self,w,editor,raw):
        super().__init__();self.w=w;self.editor=editor;self.raw=raw;self.active=None;self.cancel=Event();self.frames=[];self.pending=None
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);split=QSplitter(Qt.Vertical);split.addWidget(editor);lower=QWidget();v=QVBoxLayout(lower);split.addWidget(lower);layout.addWidget(split)
        self.ms=spin(10,60000,100);self.times=spin(1,9999,1);self.mode=QComboBox();self.mode.addItems(['顺序','并行']);self.loop=QCheckBox('循环');self.loop.setToolTip('重复整组任务，直到停止或关闭窗口')
        row(v,QLabel('间隔 ms'),self.ms,QLabel('次数'),self.times,('加入列表',self.add),('删除',self.remove),('清空',self.clear),('导入 CSV',self.load_file),('导出 CSV',self.export))
        self.grid=QTableWidget(0,7);self.grid.setHorizontalHeaderLabels(['启用','ID','类型','间隔 ms','次数','已发','数据 HEX · 双击回填']);self.grid.horizontalHeader().setStretchLastSection(True);self.grid.setAlternatingRowColors(True)
        for i,width in enumerate([66,120,135,86,76,68]):self.grid.setColumnWidth(i,width)
        self.grid.cellDoubleClicked.connect(self.fill);v.addWidget(self.grid);self.status=QLabel('离线可编辑，列表只保存加入时的快照');self.status.setWordWrap(True)
        row(v,self.mode,self.loop,('启动列表…',self.start),('停止',self.stop),self.status)
        self.timer=QTimer(self);self.timer.setInterval(5);self.timer.setTimerType(Qt.PreciseTimer);self.timer.timeout.connect(self.tick)
        if raw:
            editor.messages.hide();editor.table.hide();editor.files.hide();editor.layout().itemAt(0).layout().itemAt(1).widget().hide();editor.layout().itemAt(0).layout().itemAt(0).widget().setText('普通发送   /   原始帧 · ID 按十六进制');editor.text.setFixedHeight(78)
        else:
            editor.layout().itemAt(0).layout().itemAt(0).widget().setText('DBC 发送   /   信号组帧');editor.text.setFixedHeight(68)
        split.setSizes([370 if raw else 520,250]);self.grid.setMinimumHeight(84)
    def append(self,f,ms,n,on=True):
        if not 10<=ms<=60000 or not 1<=n<=9999:raise ValueError('间隔 10–60000 ms，次数 1–9999')
        i=len(self.frames);self.frames.append(f);self.grid.insertRow(i)
        for j,v in enumerate(['',hex(f.aid),('EXT' if f.ext else 'STD')+(' FD+BRS' if f.brs else ' FD' if f.fd else ' CAN'),ms,n,0,f.data.hex(' ').upper()]):
            item=QTableWidgetItem(str(v));self.grid.setItem(i,j,item)
            if j not in (3,4):item.setFlags(item.flags()&~Qt.ItemIsEditable)
            if j==0:item.setCheckState(Qt.Checked if on else Qt.Unchecked)
    def add(self):
        if self.active:return
        if self.editor.frame is None:return self.status.setText('请先生成有效的数据帧')
        self.append(self.editor.frame,self.ms.value(),self.times.value());self.grid.scrollToBottom()
    def clear(self):
        if not self.active:self.grid.setRowCount(0);self.frames.clear()
    def remove(self):
        i=self.grid.currentRow()
        if i>=0 and not self.active:self.grid.removeRow(i);self.frames.pop(i)
    def fill(self,i,j):
        if j in (0,3,4) or self.active:return
        self.editor.use_frame(self.frames[i])
    def params(self,i):
        ms,n=[int(self.grid.item(i,c).text()) for c in (3,4)]
        if not 10<=ms<=60000 or not 1<=n<=9999:raise ValueError('间隔或次数无效')
        return ms,n,self.grid.item(i,0).checkState()==Qt.Checked
    def export(self):
        p=QFileDialog.getSaveFileName(self,'导出到新文件','','CSV (*.csv)')[0]
        if p:
            try:self.save_csv(p);self.status.setText('已导出')
            except Exception as e:self.status.setText(str(e))
    def save_csv(self,p):
        rows=[]
        for i,f in enumerate(self.frames):
            ms,n,on=self.params(i);rows.append([hex(f.aid),len(f.data),f.data.hex(' '),'扩展帧' if f.ext else '标准帧','数据帧',ms,n,int(on),'',int(f.fd),int(f.brs)])
        with open(p,'x',newline='',encoding='utf-8-sig') as out:
            writer=csv.writer(out);writer.writerow('ID 数据长度 数据Hex 帧类型 帧格式 延时ms 次数 启用 备注 FD BRS'.split());writer.writerows(rows)
    def load_file(self):
        if self.active:return
        p=QFileDialog.getOpenFileName(self,'追加旧版或新版 CSV','','CSV (*.csv)')[0]
        if p:
            try:self.import_csv(p)
            except Exception as e:self.status.setText('未导入：'+str(e))
    def import_csv(self,p):
        data=Path(p).read_bytes();items=[]
        try:text=data.decode('utf-8-sig')
        except UnicodeError:text=data.decode('gb18030')
        for i,r in enumerate(csv.DictReader(text.splitlines()),2):
            aid=int(r['ID'],16);ext=r.get('帧类型')=='扩展帧'
            if '信号值' in r:
                matches=[(k,m) for k,m in self.w.db.items() if k[0]==aid and m['name']==r['名称'] and (not r.get('扩展') or k[1]==bool(int(r['扩展'])))]
                if len(matches)!=1:raise ValueError(f'第{i}行 DBC 未唯一匹配')
                (_,ext),m=matches[0];values=dict(a.split('=',1) for a in r['信号值'].split(';') if a);b=bytes.fromhex(r['快照']) if r.get('快照') else pack_message(m,values)
            else:
                if r.get('帧格式')=='远程帧':raise ValueError('远程帧不能按数据帧导入')
                b=bytes.fromhex(r['数据Hex'])
                if int(r['数据长度'])!=len(b):raise ValueError('长度不匹配')
            ms=int(r.get('延时ms',r.get('间隔ms',100)));n=int(r.get('次数',1));on=r.get('启用','1')=='1'
            if not 10<=ms<=60000 or not 1<=n<=9999:raise ValueError(f'第{i}行间隔或次数不支持')
            items.append((Frame(0,aid,b,ext,bool(int(r.get('FD',len(b)>8))),False,bool(int(r.get('BRS',0)))),ms,n,on))
        if not self.raw:
            for f,*_ in items:decode_message(f.data,self.w.db[f.aid,f.ext])
        for args in items:self.append(*args)
        self.status.setText(f'已追加 {len(items)} 帧；旧格式未标 FD 时按长度推断，请核对')
    def start(self):
        if self.active:return
        e=self.editor;s=self.w.channels.sources.get(e.target.currentData())
        if not s or not s.ready or s.p.passive or s.owner or e.pending:return self.status.setText('请选择空闲的正常模式通道')
        try:
            tasks=[]
            for i,f in enumerate(self.frames):
                ms,n,on=self.params(i)
                if not on:continue
                if f.fd and not s.p.fd:raise ValueError('通道不支持 FD')
                tasks.append([i,f,ms/1000,n,0,0])
            if not tasks:raise ValueError('未勾选任务')
        except Exception as exc:self.status.setText(str(exc));return
        self.parallel=self.mode.currentText().startswith("并行");self.repeat=self.loop.isChecked()
        if not ask(self,'确认发送列表',f'{s.p.channel} · {self.mode.currentText()} · 每轮 {sum(a[3] for a in tasks)} 帧\n循环：{"是，持续至停止" if self.repeat else "否"}。仅限授权台架。继续？'):return
        if not s.ready or s.done.is_set() or s.owner or self.w.channels.sources.get(e.target.currentData()) is not s:return
        self.active=s;s.owner=self;self.editor.target.setEnabled(False);self.jobs=tasks;self.cancel=Event();self.pending=None;self.counter=0;self.next_time=0;self.grid.setEnabled(False);self.timer.start();self.status.setText('发送中')
        for a in tasks:self.grid.item(a[0],5 if self.raw else 6).setText('0')
    def tick(self):
        s=self.active;now=time.monotonic()
        if not s or not s.ready or s.done.is_set():return self.stop('已断开')
        if self.pending:
            try:err=self.pending.get_nowait()
            except Empty:
                if now>self.expiry:self.stop('驱动超时，停止')
                return
            self.pending=None
            if err:return self.stop(err)
            a=self.sent;a[4]+=1;self.counter+=1;a[5]=now+a[2];self.next_time=a[5];cell=self.grid.item(a[0],5 if self.raw else 6);cell.setText(str(int(cell.text())+1));self.status.setText(f'驱动受理 {self.counter} 帧')
        todo=[a for a in self.jobs if a[4]<a[3]]
        if not todo:
            if not self.repeat:return self.stop(f'完成 · 驱动受理 {self.counter} 帧')
            for a in self.jobs:a[4]=0
            todo=self.jobs
        a=min(todo,key=lambda a:a[5]) if self.parallel else todo[0]
        if now<(a[5] if self.parallel else self.next_time):return
        try:self.sent=a;self.pending=s.submit(a[1],self.cancel);self.expiry=now+1.3
        except Exception as exc:self.stop(str(exc))
    def stop(self,text=None):
        self.timer.stop();self.cancel.set();self.pending=None;self.editor.cancel.set()
        if self.active:
            if self.active.owner is self:self.active.owner=None
            self.active=None;self.editor.target.setEnabled(True);self.grid.setEnabled(True);self.status.setText(text or '已停止')

class QueryWorker(QThread):
    result=Signal(object)
    def __init__(self,s,tx,rx,ext,requests,timeout):
        super().__init__();self.s=s;self.addr=(tx,rx,ext);self.requests=requests;self.timeout=timeout;self.cancel=Event()
    def run(self):
        n=0
        while not self.cancel.is_set() and (getattr(self,'forever',False) or n<getattr(self,'rounds',1)*len(self.requests)):
            j=n%len(self.requests);req=self.requests[j];n+=1
            if self.cancel.is_set():break
            start=time.monotonic()
            try:resp,(ok,note)=query(self.s,*self.addr,req,self.timeout,self.cancel)
            except Exception as e:resp,ok,note=b'',False,str(e)
            self.result.emit((time.strftime('%H:%M:%S'),self.s.p.channel,req.hex(' ').upper(),resp.hex(' ').upper(),round((time.monotonic()-start)*1000,1),'通过' if ok else '失败',note))
            if not ok:break
            if hasattr(self,'delays') and self.cancel.wait(self.delays[j]/1000):break

class Diagnostic(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.job=None;self.queue=[];self.records=[];v=QVBoxLayout(self);v.setSpacing(12)
        self.target=QComboBox();self.tx=QLineEdit();self.rx=QLineEdit();self.ext=QComboBox();self.ext.addItems(['标准帧','扩展帧']);self.ms=spin(100,10000,1500)
        for x in (self.tx,self.rx):x.setPlaceholderText('HEX');x.setMaximumWidth(117)
        row(v,self.target,QLabel('请求 ID'),self.tx,QLabel('响应 ID'),self.rx,self.ext,QLabel('超时 ms'),self.ms)
        self.service=QComboBox();self.service.addItems(['读取 DID','读取 DTC 数量','按状态读取 DTC','读取支持的 DTC','读取缩放信息','待机握手','自定义 PDU · 离线编辑']);self.arg=QLineEdit();self.pdu=QLineEdit();self.pdu.setPlaceholderText('原始 UDS PDU · 不含 ISO-TP 头')
        row(v,self.service,self.arg,QLabel('请求 PDU'),self.pdu,('复制',lambda:w.workspace.copy(self.pdu.text())))
        self.single=QPushButton('发送一次…');self.batch=QPushButton('执行列表…');self.single.clicked.connect(lambda:self.start(False));self.batch.clicked.connect(lambda:self.start(True))
        row(v,self.single,('加入请求列表',self.add),('删除所选',self.remove),self.batch,('停止',self.stop))
        self.stats=QLabel('通过 0   失败 0');self.stats.setObjectName('heading');v.addWidget(self.stats)
        self.requests=Grid('服务 PDU');self.requests.doubleClicked.connect(self.pick);v.addWidget(self.requests,1)
        self.status=QLabel('离线可编排与复制；在线仅支持物理寻址读取及应答握手。');self.status.setWordWrap(True);row(v,self.status,('导出记录',self.export),('清空记录',self.clear))
        self.log=Grid('时间 通道 请求 响应 耗时ms 结果 说明');v.addWidget(self.log,2);self.log.setColumnWidth(0,105);self.log.setColumnWidth(1,150);self.log.setColumnWidth(3,260)
        self.service.currentIndexChanged.connect(self.prepare);self.arg.textChanged.connect(self.generate);self.prepare();self.timer=QTimer(self);self.timer.timeout.connect(self.targets);self.timer.start(200);self.targets()
    def prepare(self,*_):
        i=self.service.currentIndex();self.arg.setEnabled(i in (0,1,2,4));self.arg.setPlaceholderText('DID / 掩码');self.arg.setText(['F190','FF','FF','','F190','',''][i]);self.pdu.setReadOnly(i!=6);self.generate()
    def generate(self,*_):
        i=self.service.currentIndex();arg=self.arg.text().strip().replace(' ','').upper();self.pdu.setText(['22 '+arg,'19 01 '+arg,'19 02 '+arg,'19 0A','24 '+arg,'3E 00',''][i])
    def targets(self):
        items=[(self.w.channels.label(s.index),s.index) for s in self.w.channels.sessions.values() if s.ready and not s.p.passive]
        if items!=getattr(self,'items',None):
            self.items=items;self.target.clear();self.target.addItem('选择通道' if items else '离线 · 编辑与复制',None)
            for n,i in items:self.target.addItem(n,i)
        s=self.w.channels.sources.get(self.target.currentData());ok=bool(s and s.ready and not s.owner and not self.job)
        self.single.setEnabled(ok and self.service.currentIndex()!=6);self.batch.setEnabled(ok and bool(self.queue))
    def request(self):
        if self.service.currentIndex()==6:raise ValueError('自定义 PDU 仅供离线复制')
        b=bytes.fromhex(self.pdu.text());validate(b);return b
    def add(self):
        try:self.queue.append((self.service.currentIndex(),self.arg.text(),self.request()))
        except Exception as e:self.status.setText(str(e));return
        self.refresh()
    def refresh(self):self.requests.store.replace([(self.service.itemText(i),b.hex(' ').upper()) for i,_,b in self.queue]);self.targets()
    def remove(self):
        i=self.requests.currentIndex().row()
        if i>=0:self.queue.pop(i);self.refresh()
    def pick(self,ix):
        i,arg,_=self.queue[ix.row()];self.service.setCurrentIndex(i);self.arg.setText(arg)
    def start(self,batch):
        s=self.w.channels.sources.get(self.target.currentData())
        if not s or not s.ready or s.p.passive or s.owner or self.job:return
        try:
            tx=int(self.tx.text(),16);rx=int(self.rx.text(),16);ext=bool(self.ext.currentIndex());reqs=[r[2] for r in self.queue] if batch else [self.request()]
            if not reqs:return
        except Exception as e:self.status.setText('参数错误：'+str(e));return
        if not ask(self,'确认诊断请求',f'{s.p.channel} · {self.ext.currentText()} · {hex(tx)} → {hex(rx)}\n物理寻址，共 {len(reqs)} 条。仅限授权台架，失败即停。'):return
        if s.owner or not s.ready or s.done.is_set():return
        job=QueryWorker(s,tx,rx,ext,reqs,self.ms.value()/1000);self.job=job;s.owner=self;job.result.connect(self.receive);job.finished.connect(self.finish);self.status.setText('等待应答…');self.targets();job.start()
    def receive(self,item):
        self.records.append(item);passed=sum(x[5]=='通过' for x in self.records);self.stats.setText(f'通过 {passed}   失败 {len(self.records)-passed}   最近耗时 {item[4]} ms');self.log.store.replace(self.records);self.log.scrollToBottom();self.status.setText(f'{len(self.records)} 条 · {item[5]} · {item[6]}')
    def finish(self):
        if self.job:
            if self.job.s.owner is self:self.job.s.owner=None
            self.job.deleteLater();self.job=None;self.targets()
    def stop(self):
        if self.job:self.job.cancel.set()
    def clear(self):self.records=[];self.log.store.replace([]);self.stats.setText('通过 0   失败 0')
    def export(self):
        path=QFileDialog.getSaveFileName(self,'导出到新文件','','CSV (*.csv)')[0]
        if not path:return
        try:
            with open(path,'x',encoding='utf-8-sig',newline='') as f:
                o=csv.writer(f);o.writerow(self.log.store.headers);o.writerows(self.records)
        except Exception as e:self.status.setText(str(e))

class Tools:
    def __init__(self,w):
        self.w=w;self.raw=Composer(w);self.raw.targets();self.raw.snapshot=self.raw_snapshot
        self.raw.layout().itemAt(0).layout().itemAt(2).widget().clicked.disconnect();self.raw.layout().itemAt(0).layout().itemAt(2).widget().clicked.connect(self.raw_snapshot)
        from .legacy import DbcLegacy,LegacyUds
        self.diag=LegacyUds(w);self.menu=QMenu(w);self.windows={};self.shortcuts=[]
        for i,(key,title,body,size) in enumerate([('raw','普通发送（原始帧）',Tasks(w,self.raw,True),(980,650)),('dbc','DBC 发送（信号）',DbcLegacy(w,w.sender),(1240,720)),('replay','数据回放（TRC / ASC / BLF）',w.lab,(1030,610)),('uds','CAN UDS 诊断',self.diag,(1120,720))]):
            dlg=Popup(w,title,body,size);self.windows[key]=dlg
            if key=='dbc':dlg.setWindowTitle('发送CAN数据');dlg.setMinimumSize(440,280)
            if key=='uds':dlg.setWindowTitle('CAN UDS 诊断');dlg.setMinimumSize(440,280)
            if i==2:self.menu.addSeparator()
            a=self.menu.addAction(title);a.triggered.connect(lambda checked=False,k=key:self.open(k));a.setShortcut(QKeySequence('Alt+'+str(i+1)));w.addAction(a)
        for parent in [w.channelbar]:
            b=QPushButton('发送 / 诊断');b.setMenu(self.menu);b.setObjectName('primary')
            parent.addWidget(b);self.button=b
    def raw_snapshot(self):
        w=self.w
        if w.current:
            a=w.frames[w.workspace.row] if w.workspace.log_mode else None
            self.raw.use_frame(Frame(0,w.current[0],w.data,w.current[1],a.fd if a else len(w.data)>8,False,a.brs if a else False))
        else:self.raw.note.setText('请先选择有效解析帧')
    def open(self,key):
        dlg=self.windows[key]
        if not dlg.isVisible():
            size=self.w.screen().availableGeometry().size()
            dlg.resize(min(dlg.width(),size.width()-28),min(dlg.height(),size.height()-58))
        if dlg.isMinimized():dlg.showNormal()
        else:dlg.show()
        dlg.raise_();dlg.activateWindow();return dlg
    def stop(self):
        for dlg in self.windows.values():dlg.body.stop()
        if self.diag.job and not self.diag.job.wait(1800):return False
        self.diag.saving(False)
        return True
