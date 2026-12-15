from core.precision import check_edit,physical,text,hexraw,details
from .tools_tx import *
from . import tools_tx
from .legacy_fields import SERVICES
from PySide6.QtWidgets import QTreeWidget,QTreeWidgetItem,QAbstractItemView,QScrollArea,QGridLayout,QSizePolicy
from PySide6.QtCore import QByteArray
from dataclasses import replace
from html import escape
from core.codec import decode_message

def label(text):return QLabel(text)

def btn(name,fn):
    b=QPushButton(name);b.clicked.connect(lambda _:fn());return b

def box():
    w=QWidget();v=QVBoxLayout(w);v.setContentsMargins(3,3,3,3);v.setSpacing(4);return w,v

def line(v,*args):
    h=QHBoxLayout();h.setSpacing(5);v.addLayout(h)
    for a in args:
        if a is None:h.addStretch()
        elif isinstance(a,str):h.addWidget(QLabel(a))
        elif isinstance(a,tuple):h.addWidget(*a)
        else:h.addWidget(a)

def grid(names,widths,stretch):
    t=QTableWidget(0,len(names));t.setHorizontalHeaderLabels(names);t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(30);t.setAlternatingRowColors(True);t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setSelectionMode(QAbstractItemView.SingleSelection);t.setWordWrap(False);t.setShowGrid(False);t.setEditTriggers(QAbstractItemView.DoubleClicked|QAbstractItemView.EditKeyPressed)
    for i,v in enumerate(widths):t.setColumnWidth(i,v)
    t.horizontalHeader().setSectionResizeMode(stretch,QHeaderView.Stretch);return t

def put(t,data,editable=-1,check=None):
    i=t.rowCount();t.insertRow(i)
    for j,x in enumerate(data):
        c=QTableWidgetItem(str(x));c.setToolTip(str(x));t.setItem(i,j,c)
        if j!=editable:c.setFlags(c.flags()&~Qt.ItemIsEditable)
        if j==0 and check is not None:c.setCheckState(Qt.Checked if check else Qt.Unchecked)
    return i

class Layout:
    def setup(self,key,size,parts):
        self.parts=parts;self.key=key;self.size0=size
        for i,(p,n) in enumerate(parts):
            p.setChildrenCollapsible(False);p.setHandleWidth(5);p.setStretchFactor(0,0);p.setStretchFactor(1,1);k=f'{key}/split{i}'
            if not p.restoreState(self.w.cfg.value(k,QByteArray())):p.setSizes([n,900])
            p.splitterMoved.connect(lambda *_,a=p,b=k:self.w.cfg.setValue(b,a.saveState()))
    def reset(self):
        self.window().resize(*self.size0)
        for i,(p,n) in enumerate(self.parts):
            self.w.cfg.remove(f'{self.key}/split{i}');p.setSizes([n,max(1,(p.height() if i else p.width())-n-5)])
        self.status.setText('布局已恢复默认')

class DbcLegacy(Tasks,Layout):
    def __init__(self,w,e):
        super().__init__(w,e,False);self.busy=False;self.keys=[];v=self.layout();self.back=v.itemAt(0).widget();self.back.hide();self.old=self.grid;self.mode.clear();self.mode.addItems(['并行发送','顺序发送']);self.loop.setText('循环发送');self.loop.toggled.connect(self.times.setDisabled);self.times.setFixedWidth(72);self.runbtn=btn('列表发送',lambda:self.stop() if self.active else self.start());self.runbtn.setObjectName('primary')
        line(v,'通道',e.target,btn('复位布局',self.reset),None,'发送模式',self.mode,'发送次数',self.times,self.loop,self.runbtn)
        h=QSplitter(Qt.Horizontal);v.addWidget(h,1);left,l=box();h.addWidget(left);line(l,'消息列表','双击 / 右键加入',None,btn('打开 DBC',w.browse))
        self.messages=grid(['#','消息名称','ID(Hex)','发送者','周期'],[34,158,74,76,50],1);l.addWidget(self.messages);self.messages.setColumnWidth(2,101);self.messages.cellDoubleClicked.connect(lambda i,j:self.insert(i));self.messages.setContextMenuPolicy(Qt.CustomContextMenu);self.messages.customContextMenuRequested.connect(self.menu)
        vert=QSplitter(Qt.Vertical);h.addWidget(vert);top,t=box();vert.addWidget(top);ops=QPushButton('列表操作');menu=QMenu(ops);ops.setMenu(menu)
        for title,fn in [('导出列表…',self.export),('导入列表…',self.load_file),('清空列表',self.clear)]:menu.addAction(title).triggered.connect(fn)
        line(t,'发送列表','勾选启用，双击间隔改周期',None,ops,btn('移除',self.remove))
        self.grid=grid(['启用','消息名称','ID(Hex)','DLC','原始数据(Hex)','间隔(ms)','已发'],[50,158,78,47,240,83,52],4);t.addWidget(self.grid);self.grid.currentCellChanged.connect(lambda i,*_:self.select(i));self.grid.setMouseTracking(True);self.grid.setColumnWidth(2,101)
        lower,b=box();vert.addWidget(lower);self.title=QLabel('信号');line(b,(self.title,1),'双击「实际值」直接改，原始数据立即更新')
        self.signals=grid(['#','信号名称','原始值','实际值','单位','转换比','偏移','起始位','位宽','最小值','最大值'],[30,150,72,80,52,65,50,63,45,66,66],1);b.addWidget(self.signals);self.signals.cellChanged.connect(self.commit)
        self.signals.setContextMenuPolicy(Qt.CustomContextMenu);self.signals.customContextMenuRequested.connect(self.copy_signal)
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);self.status.setMaximumHeight(42);line(v,(self.status,1),btn('取当前解析帧',self.snapshot),btn('复制 DATA',lambda:self.copy_data(False)),btn('复制 ID + DATA',lambda:self.copy_data(True)),e.kind,e.send)
        self.setup('dbc',(1240,720),[(h,430),(vert,300)]);self.reload();e.kind.currentIndexChanged.connect(self.kind);e.timer.timeout.connect(self.sync)
    def reload(self):
        self.keys=sorted(self.w.db);self.messages.setRowCount(0)
        for i,k in enumerate(self.keys):
            m=self.w.db[k];put(self.messages,[i+1,m['name'],f'0x{k[0]:X}'+(' EXT' if k[1] else ''),m['transmitter'],m['cycle_ms'] or '-'])
        if hasattr(self,'finder'):self.finder.refresh()
        self.status.setText('双击左侧消息加入发送列表' if self.keys else '未加载 DBC，请打开文件')
    def menu(self,pt):
        i=self.messages.rowAt(pt.y());menu=QMenu(self);menu.addAction('添加到发送列表')
        if i>=0 and menu.exec(self.messages.viewport().mapToGlobal(pt)):self.insert(i)
    def insert(self,i):
        if self.active or i<0:return
        k=self.keys[i];m=self.w.db[k];data=bytes(m['dlc']);errors=[]
        for sig in sorted(m['signals'],key=lambda a:a is not m.get('switch')):
            if not any(x is sig for x,_,_ in decode_message(data,m)):continue
            v=sig['start_value'] if sig['start_value'] is not None else max(0,sig.get('min') or 0)
            try:data=pack_message(m,{sig['name']:v},data)
            except ValueError:errors.append(sig['name'])
        try:self.append(Frame(0,k[0],data,k[1],len(data)>8,False),max(10,m['cycle_ms'] or 100),1)
        except Exception as exc:self.status.setText(str(exc))
        if hasattr(self,'finder'):self.finder.locate(k)
        if errors:self.status.setText('默认值无法精确表示，保留原始位：'+','.join(errors))
    def append(self,f,ms,n,on=True):
        k=f.aid,f.ext;m=self.w.db[k];decode_message(f.data,m)
        if self.active:return
        for i,a in enumerate(self.frames):
            if k==(a.aid,a.ext):self.grid.selectRow(i);self.status.setText('已在发送列表中');return
        self.frames.append(f);i=put(self.grid,['',m['name'],f'0x{f.aid:X}'+(' EXT' if f.ext else ''),len(f.data),f.data.hex(' ').upper(),ms,0],5,on);self.grid.selectRow(i);self.select(i)
    def snapshot(self):
        if not self.w.current or self.active:return
        self.busy=True
        try:self.editor.snapshot();f=self.editor.frame
        finally:self.busy=False
        if not f:return
        for i,old in enumerate(self.frames):
            if (old.aid,old.ext)==(f.aid,f.ext):
                if tools_tx.ask(self,'替换快照','使用当前分析帧替换列表中的同号报文？'):
                    self.frames[i]=f;self.grid.item(i,4).setText(f.data.hex(' ').upper())
                self.grid.selectRow(i);self.select(i);return
        self.append(f,max(10,self.w.db[f.aid,f.ext]['cycle_ms'] or 100),1)
    def clear(self):
        if self.active:return
        self.frames.clear();self.grid.setRowCount(0);self.select(-1)
    def remove(self):
        i=self.grid.currentRow()
        if self.active or i<0:return
        self.frames.pop(i);self.grid.removeRow(i)
        if self.frames:self.grid.selectRow(min(i,len(self.frames)-1))
        self.select(self.grid.currentRow())
    def select(self,i):
        self.busy=True
        try:
            self.signals.setRowCount(0);self.title.setText('信号')
            if not 0<=i<len(self.frames):self.editor.frame=None;self.editor.send.setEnabled(False);return
            f=self.frames[i];k=f.aid,f.ext;m=self.w.db[k];self.title.setText(f"信号 · 0x{f.aid:X} {m['name']}");self.editor.use_frame(f);self.editor.targets()
            active={s['name']:(r,x) for s,r,x in decode_message(f.data,m)}
            for j,s in enumerate(m['signals']):
                name=s['name'];r,x=active.get(name,(None,None));lo=s['min'];hi=s['max']
                def num(v):return text(v)
                if lo is None and hi is None:
                    p=s['plan'];bounds=[physical(s,a) for a in (-p.sign,p.mask-p.sign)];lo='≈'+num(min(bounds));hi='≈'+num(max(bounds))
                put(self.signals,[j+1,name,hexraw(s,r) if r is not None else '—',num(x) if x is not None else '未激活',s['unit'],num(s['factor']),num(s['offset']),s['start_bit'],s['length'],num(lo),num(hi)],3 if x is not None else -1)
                if r is not None and s['length']>64:
                    for col in (2,3):self.signals.item(j,col).setToolTip(details(s,r,x))
        finally:self.busy=False
    def kind(self,idx):
        i=self.grid.currentRow()
        if self.busy or i<0 or self.active:return
        try:self.frames[i]=replace(self.frames[i],fd=bool(idx),brs=idx==2)
        except ValueError:self.status.setText('长度超过经典 CAN 上限');self.select(i)
    def commit(self,j,col):
        if col!=3 or self.busy or self.active:return
        i=self.grid.currentRow();f=self.frames[i];m=self.w.db[f.aid,f.ext];s=m['signals'][j];name=s['name']
        try:
            val=self.signals.item(j,3).text();lo,hi=s['min'],s['max']
            expected=check_edit(s,val)
            data=pack_message(m,{name:val},f.data)
            actual=next((x for field,_,x in decode_message(data,m) if field is s),None)
            if actual!=expected:raise ValueError('组帧回读不一致，已保留原值')
            self.frames[i]=replace(f,data=data);cell=self.grid.item(i,4);cell.setText(data.hex(' ').upper());cell.setToolTip(cell.text());self.status.setText(name+' 已更新')
        except Exception as exc:self.status.setText(str(exc))
        self.select(i);self.signals.setCurrentCell(j,3)
    def copy_signal(self,pt):
        i=self.signals.rowAt(pt.y());menu=QMenu(self);menu.addAction('复制信号名')
        if i<0:return
        menu.addAction('复制完整 Raw HEX');menu.addAction('复制完整物理值');menu.addAction('查看 HEX / DEC / BIN')
        act=menu.exec(self.signals.viewport().mapToGlobal(pt))
        if not act:return
        j=menu.actions().index(act)
        if j<3:self.w.workspace.copy(self.signals.item(i,j+1).text());return
        k=self.grid.currentRow()
        if k<0:return
        f=self.frames[k];m=self.w.db[f.aid,f.ext];sig=m['signals'][i]
        for s,r,x in decode_message(f.data,m):
            if s is sig:
                from .wide import show_value
                show_value(self,s,r,x);return
    def copy_data(self,include):
        i=self.grid.currentRow()
        if i>=0:
            f=self.frames[i];self.w.workspace.copy((f'0x{f.aid:X} ' if include else '')+f.data.hex(' ').upper())
    def params(self,i):
        ms=int(self.grid.item(i,5).text())
        if not 10<=ms<=60000:raise ValueError('当前版本发送间隔必须是 10–60000 ms')
        return ms,self.times.value(),self.grid.item(i,0).checkState()==Qt.Checked
    def sync(self):
        if self.editor.pending:self.last_reply=True
        elif getattr(self,'last_reply',False):self.status.setText(self.editor.feedback.text());self.last_reply=False
        self.runbtn.setText('停止发送' if self.active else '列表发送');self.signals.setEnabled(not self.active);self.editor.kind.setEnabled(not self.active)
    def save_csv(self,p):
        rows=[]
        for i,f in enumerate(self.frames):
            m=self.w.db[f.aid,f.ext];ms,n,on=self.params(i);values=';'.join(f"{s['name']}={text(x)}" for s,r,x in decode_message(f.data,m));rows.append([hex(f.aid),m['name'],ms,int(on),values,int(f.fd),int(f.brs),f.data.hex(' '),int(f.ext)])
        with open(p,'x',encoding='utf-8-sig',newline='') as file:
            out=csv.writer(file);out.writerow('ID 名称 间隔ms 启用 信号值 FD BRS 快照 扩展'.split());out.writerows(rows)

class LegacyUds(QWidget,Layout):
    def __init__(self,w):
        super().__init__();self.w=w;self.job=None;self.records=[];self.saved=None;self.queue=[];v=QVBoxLayout(self);v.setSpacing(5);v.setContentsMargins(0,0,0,0)
        self.tx=QLineEdit('704');self.func=QLineEdit('7DF');self.rx=QLineEdit('705');self.ms=spin(100,10000,1000);self.ms.setFixedWidth(102)
        for edit in (self.tx,self.func,self.rx):edit.setFixedWidth(70)
        self.addr=QComboBox();self.addr.addItems(['物理地址','功能地址']);self.live=QCheckBox('实时保存');self.live.clicked.connect(self.saving)
        line(v,'物理地址',self.tx,'功能地址',self.func,'响应地址',self.rx,'超时 ms',self.ms,self.addr,None,self.live,btn('导出日志',self.export),btn('清空日志',self.clear),btn('复位布局',self.reset))
        self.keep=QCheckBox('保活 3E（每 2 秒）');self.keep.setEnabled(False);self.keep.setToolTip('本版不自动发起周期诊断');self.target=QComboBox();self.ext=QComboBox();self.ext.addItems(['标准帧','扩展帧'])
        line(v,'会话 — · 安全 未解锁',None,'通道',self.target,self.ext,self.keep)
        pane=QSplitter(Qt.Horizontal);v.addWidget(pane,1);left,l=box();pane.addWidget(left);l.addWidget(label('服务列表 · 点击填入请求 PDU'));self.tree=QTreeWidget();self.tree.setHeaderHidden(True);self.tree.setIndentation(13);l.addWidget(self.tree);self.items_by_code={};groups={}
        for group,name,code,fields in SERVICES:
            if group not in groups:groups[group]=QTreeWidgetItem(self.tree,[group])
            item=QTreeWidgetItem(groups[group],[name]);item.setData(0,Qt.UserRole,code);self.items_by_code[code]=item
        self.tree.expandAll();self.tree.currentItemChanged.connect(self.changed);right,r=box();pane.addWidget(right);self.caption=label('服务参数 · 点左侧服务切换');self.caption.setObjectName('heading');r.addWidget(self.caption)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFixedHeight(70);r.addWidget(self.scroll)
        self.execbtn=btn('执行',self.execute);self.generatebtn=btn('生成 PDU',self.generate);self.filebtn=btn('载入文件…',lambda:None);self.filebtn.setEnabled(False);self.explain=label('');self.explain.setWordWrap(True)
        line(r,self.execbtn,self.generatebtn,self.filebtn,(self.explain,1))
        self.pdu=QLineEdit('10 03');self.check=QCheckBox('校验响应');self.check.setChecked(True);self.single=btn('立即发送',lambda:self.start(False));line(r,'请求 PDU',(self.pdu,1),self.check,self.single)
        self.resp=QLineEdit('—');self.resp.setReadOnly(True);line(r,'响应 PDU',(self.resp,1));line(r,btn('添加到列表',self.add),btn('移除',self.remove),None,btn('复制请求',lambda:w.workspace.copy(self.pdu.text())))
        r.addWidget(label('发送列表'));self.requests=grid(['选择','名称','请求 PDU','地址','延时ms','结果'],[52,175,210,73,76,76],2);self.requests.setMinimumHeight(89);r.addWidget(self.requests,3)
        r.addWidget(label('收发日志'));self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setLineWrapMode(QPlainTextEdit.NoWrap);self.log.setMinimumHeight(70);r.addWidget(self.log,2)
        self.times=spin(1,9999,1);self.loop=QCheckBox('循环发送');self.loop.toggled.connect(self.times.setDisabled);self.batch=btn('列表发送',lambda:self.stop() if self.job else self.start(True));self.stats=label('');self.reset_stats()
        line(v,'发送次数',self.times,self.loop,self.batch,self.stats,None,btn('重置统计',self.reset_stats));self.status=label('');self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);v.addWidget(self.status)
        self.setup('uds',(1120,720),[(pane,300)]);self.timer=QTimer(self);self.timer.timeout.connect(self.targets);self.timer.start(200);self.tree.setCurrentItem(self.items_by_code[0x10]);self.targets()
    def changed(self,item,prev):
        if not item or item.data(0,Qt.UserRole) is None:return
        self.code=item.data(0,Qt.UserRole);_,name,_,fields=next(a for a in SERVICES if a[2]==self.code);self.caption.setText('服务参数 · '+name);self.controls={};form=QWidget();g=QGridLayout(form);g.setContentsMargins(3,2,3,2);g.setVerticalSpacing(3);j=c=0
        for k,text,kind,options,default in fields:
            wide=k in ('data','path','alg','did','comm','mask','rec')
            if wide and c:j+=1;c=0
            if kind=='select':
                edit=QComboBox();edit.addItems(options);edit.setCurrentIndex(next((i for i,o in enumerate(options) if o.split()[0]==default),0))
            else:edit=QLineEdit(default)
            if k=='alg':edit.setReadOnly(True);edit.setPlaceholderText('只展示旧版字段，不执行脚本')
            g.addWidget(label(text),j,c);g.addWidget(edit,j,c+1,1,3 if wide else 1);self.controls[k]=edit;c+=2
            if wide or c>=4:j+=1;c=0
        if not fields:g.addWidget(label('该服务没有参数表单，直接编辑下方请求 PDU'),0,0)
        self.scroll.setWidget(form);self.scroll.setFixedHeight(max(46,min(154,form.sizeHint().height()+6)));supported=self.code in (0x22,0x24,0x19,0x3e)
        self.filebtn.setVisible(self.code==0x36);self.generatebtn.setEnabled(supported);self.explain.setText('在线仅限已支持的物理寻址读取或握手' if supported else '字段对照 · 本服务仅供查看，未开放执行');self.status.setText('已选择 '+name)
        self.pdu.setText('10 03' if self.code==0x10 else f'{self.code:02X}')
        if supported:self.generate()
        self.targets()
    def value(self,k):
        e=self.controls[k];return e.currentText().split()[0] if isinstance(e,QComboBox) else e.text().strip()
    def generate(self):
        try:
            code=self.code;data=self.value('did') if code in (0x22,0x24) else self.value('sub')
            if code==0x19 and data in ('01','02'):data+=' '+self.value('mask')
            b=bytes([code])+bytes.fromhex(data);validate(b);self.pdu.setText(b.hex(' ').upper());self.status.setText('请求已生成');return True
        except Exception as exc:self.status.setText(str(exc));self.pdu.clear();return False
    def execute(self):
        if self.generate():self.start(False)
    def targets(self):
        items=[(self.w.channels.label(s.index),s.index) for s in self.w.channels.sessions.values() if s.ready and not s.p.passive]
        if items!=getattr(self,'available',None):
            self.available=items;self.target.clear();self.target.addItem('选择通道' if items else '离线 · 编辑与复制',None)
            for name,i in items:self.target.addItem(name,i)
        s=self.w.channels.sources.get(self.target.currentData());ok=bool(s and s.ready and not s.owner and not self.job and not self.addr.currentIndex())
        self.single.setEnabled(ok and self.generatebtn.isEnabled());self.execbtn.setEnabled(self.single.isEnabled());self.batch.setEnabled(bool(self.job or (ok and self.queue)));self.batch.setText('停止发送' if self.job else '列表发送')
    def add(self):
        if self.job:return
        try:
            req=bytes.fromhex(self.pdu.text());func=self.addr.currentIndex();tx=int((self.func if func else self.tx).text(),16);name=self.items_by_code[req[0]].text(0) if req[0] in self.items_by_code else '自定义'
        except Exception:self.status.setText('请求或地址无效');return
        self.queue.append((req,tx,func,self.check.isChecked()));put(self.requests,['',name,req.hex(' ').upper(),f'{tx:03X}',50,'-'],4,True);self.targets()
    def remove(self):
        i=self.requests.currentRow()
        if not self.job and i>=0:self.queue.pop(i);self.requests.removeRow(i);self.targets()
    def start(self,batch):
        s=self.w.channels.sources.get(self.target.currentData())
        if not s or not s.ready or s.p.passive or s.owner or self.job:return
        try:
            if self.addr.currentIndex():raise ValueError('功能寻址仅离线展示')
            tx=int(self.tx.text(),16);rx=int(self.rx.text(),16);ext=bool(self.ext.currentIndex());self.plan=[]
            if batch:
                for i,(req,addr,func,check) in enumerate(self.queue):
                    if self.requests.item(i,0).checkState()!=Qt.Checked:continue
                    gap=int(self.requests.item(i,4).text())
                    if func or addr!=tx or not 0<=gap<=60000:raise ValueError('仅支持同一物理地址，延时 0–60000 ms')
                    validate(req);self.plan.append((i,req,check,gap))
            else:
                req=bytes.fromhex(self.pdu.text());validate(req);self.plan=[(-1,req,self.check.isChecked(),0)]
            if not self.plan:raise ValueError('没有勾选的请求')
        except Exception as exc:self.status.setText(str(exc));return
        self.cycles=self.times.value() if batch else 1;self.forever=batch and self.loop.isChecked()
        if not tools_tx.ask(self,'诊断请求确认',f'{s.p.channel} · {tx:X} → {rx:X} · {len(self.plan)} 条 · '+('循环至停止' if self.forever else f'{self.cycles} 次')+'。仅限授权台架，失败即停。'):return
        if s.owner or not s.ready or s.done.is_set() or self.target.currentData()!=s.index:return
        self.pos=0;self.stop_flag=False;self.txid=tx;self.rxid=rx;self.job=QueryWorker(s,tx,rx,ext,[a[1] for a in self.plan],self.ms.value()/1000);s.owner=self;self.job.rounds=self.cycles;self.job.forever=self.forever;self.job.delays=[a[3] for a in self.plan];self.job.result.connect(self.receive);self.job.finished.connect(self.finish);self.requests.setDisabled(True);self.job.start();self.targets()
    def receive(self,item):
        i,req,check,gap=self.plan[self.pos%len(self.plan)];self.pos+=1;self.records.append(item);result=item[5] if check else '未检查';self.resp.setText(item[3] or '（无响应）')
        if i>=0:self.requests.item(i,5).setText(result)
        self.counts[result]+=1;self.update_stats();self.status.setText(item[6]);self.status.setToolTip(item[6]);color='#169a72' if result=='通过' else '#d07730' if result=='未检查' else '#d35354'
        for text,c in [(f'[{item[0]}] → [{self.txid:03X}] {item[2]}','#428be3'),(f'    ← [{self.rxid:03X}] {self.resp.text()}',color),(f'    {result} · {item[6]} · {item[4]} ms',color)]:
            self.log.appendHtml(f'<span style="color:{c}">{escape(text)}</span>')
            if self.saved:
                try:self.saved.write(text+'\n');self.saved.flush()
                except OSError as exc:self.saved=None;self.live.setChecked(False);self.status.setText(str(exc))
    def finish(self):
        self.requests.setEnabled(True);Diagnostic.finish(self)
    def stop(self):
        if self.job:self.job.cancel.set()
    def reset_stats(self):self.counts={'通过':0,'失败':0,'未检查':0};self.update_stats()
    def update_stats(self):
        c=self.counts;self.stats.setText(f"测试 {sum(c.values())}  ·  通过 {c['通过']}  ·  未通过 {c['失败']}  ·  未检查 {c['未检查']}")
    def clear(self):self.log.clear();self.records.clear()
    def saving(self,yes):
        if self.saved:self.saved.close();self.saved=None
        if yes:
            p=QFileDialog.getSaveFileName(self,'实时保存到新文件','','日志 (*.txt)')[0]
            if p:
                try:self.saved=open(p,'x',encoding='utf8')
                except OSError as exc:self.status.setText(str(exc))
            self.live.setChecked(bool(self.saved))
    def export(self):
        p=QFileDialog.getSaveFileName(self,'导出日志到新文件','','日志 (*.txt)')[0]
        if p:
            try:
                with open(p,'x',encoding='utf8') as f:f.write(self.log.toPlainText())
            except OSError as exc:self.status.setText(str(exc))
