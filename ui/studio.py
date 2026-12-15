from PySide6.QtWidgets import *
from PySide6.QtGui import QKeySequence,QDrag
from PySide6.QtCore import *
from pathlib import Path
from dataclasses import asdict,replace
from core.channels import Profile
from core.bindings import Binding,fingerprint
from core.dbc import parse_dbc
from core.logs import Frame
from core.codec import decode_message
import json,re,os,copy,hashlib

class Scan(QThread):
    def run(self):
        try:
            from ui.channels import available
            self.data={k:(v,fd) for k,v,fd in available() if k!='PCAN_NONEBUS'}
        except Exception as ex:self.error=str(ex)

def menu_button(bar,name):
    b=QToolButton();b.setText(name);b.setPopupMode(QToolButton.InstantPopup);m=QMenu(b);b.setMenu(m);bar.addWidget(b);return m

def frame_controls(d,t):
    s=d.host.studio
    for b in t.findChildren(QPushButton):
        if b.text()!='取当前解析帧' or (d.dbc and t.editor.isAncestorOf(b)):continue
        b.clicked.disconnect();b.setText('获取选中报文');b.setToolTip('最近点击的 CAN 或 DBC 快照，未选时取主分析帧；不发送');b.clicked.connect(lambda _=False:s.get_frame(t,d.dbc))
        btn=QToolButton(t);btn.setText('来源');m=QMenu(btn);btn.setMenu(m);btn.setPopupMode(QToolButton.InstantPopup)
        for i,label in enumerate(['从 CAN / DBC 视图选择…','主日志 / 手动解析帧','独立分析窗口…','最近选中…']):m.addAction(label,lambda _,n=i:s.pick(t,d.dbc,n))
        def find(l):
            for i in range(l.count()):
                x=l.itemAt(i)
                if x.widget() is b:l.insertWidget(i+1,btn);return True
                if x.layout() and find(x.layout()):return True
        if not find(t.layout()) and not find(t.editor.layout()):t.layout().addWidget(btn)
        b.show();break
    t.grid.setAcceptDrops(True);t.grid.viewport().setAcceptDrops(True);t.grid.viewport().installEventFilter(s);t.grid.viewport().destination=(t,d.dbc)

def drag_grid(w,v):
    g=v.grid;g.setDragEnabled(True);g.store.frame_drag=True
    def start(a):
        s=w.studio;r=getattr(g,'pressed_frame',None)
        if not r:return
        drag=QDrag(g);md=QMimeData();md.setData('application/x-buslens-frame',b'1');drag.setMimeData(md);s.drag=g,r
        try:drag.exec(Qt.CopyAction)
        finally:s.drag=None
    g.startDrag=start
    g.pressed.connect(lambda ix:setattr(g,'pressed_frame',w.studio.capture(v,ix)))

class Studio(QObject):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.file=None;self.last=None;self.recent=[];self.base=w.windowTitle();self.drag=None;self.scan=None;self.saved=None
        bar=w.findChild(QToolBar,'toolbar');bar.addSeparator();m=menu_button(bar,'工作区 ▾');self.menu=m
        for title,key,fn in [('新建工作区','Ctrl+Shift+N',lambda:self.switch('new')),('打开工作区…','Ctrl+Shift+O',self.browse),('保存当前工作区','',w.save),('工作区另存为…','Ctrl+Shift+S',self.save_as),('保存为默认工作区','',self.make_default),('返回默认工作区','',lambda:self.switch('default'))]:
            a=m.addAction(title,lambda _=False,f=fn:f())
            if key:a.setShortcut(QKeySequence(key));w.addAction(a)
        self.hist=m.addMenu('最近打开');self.hist.aboutToShow.connect(self.fill)
        from ui.arrange import Arrange
        from ui.capture35 import Logs
        self.layout=Arrange(self,menu_button(bar,'布局 ▾'));self.logs=Logs(self,bar)
        self.set_pins(w.ini.value('pinned',[],type=list));self.layout.checkpoint();self.title();self.default=self.snap()
        self.tick=QTimer(self);self.tick.timeout.connect(self.check);self.tick.start(1800)
    def check(self):
        if self.file and not self.w._exiting and not self.layout.drag:self.title(self.snap()!=self.saved)
    def title(self,dirty=False):self.w.setWindowTitle(self.base+' · '+(self.file.name if self.file else '默认工作区')+(' *' if dirty else ''))
    def changed(self):self.title(True)
    def start_scan(self):
        if self.scan:return
        self.w.hw.setText(0,'PCAN · 扫描中…');self.scan=Scan(self);self.scan.finished.connect(self.scanned);self.scan.start()
    def scanned(self):
        if hasattr(self.scan,'error'):self.w.hw.setText(0,'PCAN · 扫描失败');self.w.statusBar().showMessage(self.scan.error);return
        self.w.ch.info=self.scan.data;self.w.rebuild_hw()
    def profiles(self):
        if self.file:return self.changed()
        w=self.w;w.engine.cfg.setValue('profiles',json.dumps([asdict(p) for p in w.ch.profiles.values()],ensure_ascii=False));w.engine.cfg.sync()
    def defaults_meta(self):self.w.ini.setValue('pinned',self.pins());self.profiles()
    def pins(self):return [d.objectName() for d in [self.w.device,*self.w.views.values()] if getattr(d,'_pinned',False)]
    def set_pins(self,names):
        for d in [self.w.device,*self.w.views.values()]:
            if d.isFloating() and (d.objectName() in names)!=d._pinned:d._pin_btn.click()
    def snap(self):
        w=self.w
        return json.loads(json.dumps(dict(schema='BusLens/1',views=[dict(d.widget().state(),id=k,name=d.windowTitle()) for k,d in w.views.items()],layout=bytes(w.saveState(9).toHex()).decode(),geometry=bytes(w.saveGeometry().toHex()).decode(),pins=self.pins(),sim=w.bus.cfg,profiles=[asdict(p) for p in w.ch.profiles.values()],main=getattr(w.engine,'db_path','') or ''),allow_nan=False))
    def refs(self,obj):
        yield obj,'main'
        for p in obj['profiles']:yield p,'dbc'
        for v in obj['views']:
            if 'dbc' in v:yield v,'dbc'
            if v.get('picker',{}).get('path'):yield v['picker'],'path'
            for b in v.get('bindings',[]):
                if b.get('path'):yield b,'path'
    def remember(self,p):
        a=[str(p)]+[x for x in self.w.ini.value('recent35',[],type=list) if x!=str(p)];self.w.ini.setValue('recent35',a[:10]);self.w.ini.sync()
    def fill(self):
        self.hist.clear()
        for p in self.w.ini.value('recent35',[],type=list):self.hist.addAction(p,lambda _=False,x=p:self.switch(Path(x)))
    def save_as(self):
        p=QFileDialog.getSaveFileName(self.w,'工作区另存为','','BusLens (*.blws)')[0]
        if not p:return False
        if not self.file:self.save_default()
        return self.write(Path(p) if Path(p).suffix else Path(p+'.blws'))
    def write(self,p):
        if not p.is_absolute():return self.save_as()
        try:
            if p.suffix.lower()!='.blws':raise ValueError('请选择 .blws 文件')
            obj=self.snap();obj['relative']={};obj['hash']={}
            for ref,key in self.refs(obj):
                v=ref.get(key)
                if v and v not in obj['hash'] and Path(v).is_file():
                    obj['hash'][v]=hashlib.sha256(Path(v).read_bytes()).hexdigest()
                    try:obj['relative'][v]=os.path.relpath(v,p.parent)
                    except ValueError:pass
            raw=json.dumps(obj,ensure_ascii=False,indent=1).encode();f=QSaveFile(str(p));f.setDirectWriteFallback(False)
            if not f.open(QIODevice.WriteOnly) or f.write(raw)!=len(raw) or not f.commit():raise OSError(f.errorString())
            assert p.read_bytes()==raw
            self.file=p;self.saved=self.snap();self.layout.checkpoint();self.title();self.remember(p);self.w.statusBar().showMessage('工作区已保存：'+str(p),4000);return True
        except Exception as ex:QMessageBox.warning(self.w,'工作区未保存',str(ex));return False
    def save_default(self):
        self.w.save();self.default=self.snap();self.layout.checkpoint()
    def make_default(self):
        if QMessageBox.question(self.w,'替换默认配置','将当前布局与监控设置保存为默认工作区？')!=QMessageBox.Yes:return
        old=self.file;self.file=None
        try:self.save_default()
        finally:self.file=old
    def browse(self):
        p=QFileDialog.getOpenFileName(self.w,'打开工作区','','BusLens (*.blws)')[0]
        if p:self.switch(Path(p))
    def confirm(self):
        if not self.file or self.snap()==self.saved:return True
        r=QMessageBox.question(self.w,'未保存更改','保存当前工作区？',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        return r==QMessageBox.Discard or (r==QMessageBox.Save and self.write(self.file))
    def before_close(self):
        if self.scan and self.scan.isRunning():self.w.statusBar().showMessage('扫描中，请稍后退出');return False
        return self.confirm() and self.logs.before_close()
    def read(self,p):
        if p.stat().st_size>32*1024**2:raise ValueError('工作区过大')
        obj=json.loads(p.read_text('utf8'));ids=set()
        if obj['schema']!='BusLens/1' or len(obj['views'])>128 or not isinstance(obj['sim'],dict):raise ValueError('不兼容的工作区')
        for v in obj['views']:
            if v['id'] in ids or not re.fullmatch('view[0-9]{1,8}',v['id']) or v['kind'] not in range(4) or v.get('style',0) not in range(5):raise ValueError('视图参数异常')
            if not 0<=v.get('angle',28)<=110 or not 4<=v.get('depth',36)<=150:raise ValueError('图表参数无效')
            ids.add(v['id']);[Binding.load(b) for b in v.get('bindings',[])]
        for k in ['layout','geometry']:bytes.fromhex(obj[k])
        mapped={}
        for ref,key in self.refs(obj):
            v=ref.get(key)
            if not v:continue
            if v not in mapped:
                rel=obj.get('relative',{}).get(v);expect=obj.get('hash',{}).get(v)
                def ok(q):return q.suffix.lower()=='.dbc' and not str(q).startswith(chr(92)*2) and q.is_file() and (not expect or hashlib.sha256(q.read_bytes()).hexdigest()==expect)
                q=next((q for q in ([p.parent/rel] if rel else [])+[Path(v)] if ok(q)),None)
                if q is None:
                    s=QFileDialog.getOpenFileName(self.w,'重新定位原数据库：'+Path(v).name,'','DBC (*.dbc)')[0]
                    if not s or not ok(Path(s)):raise ValueError('数据库缺失或内容变化，未切换')
                    q=Path(s)
                parse_dbc(q);mapped[v]=str(q.resolve())
            ref[key]=mapped[v]
        for d in obj['profiles']:Profile(**d).timing()
        return obj
    def switch(self,p):
        w=self.w
        if w.ch.sessions or w.ch.record or self.logs.job or w.bus.online or any(t.active or t.editor.pending for d in w.sends.values() for t in d.pages()):return w.statusBar().showMessage('请先停止模拟、录制、发送及硬件会话，再切换工作区')
        if not self.confirm():return
        if not self.file:self.save_default()
        old=self.snap();w.autosave.stop()
        try:
            obj=self.read(p) if isinstance(p,Path) else self.default if p=='default' else dict(old,views=[],profiles=[],main='',pins=[],layout='',sim={})
            try:self.apply(obj)
            except Exception:self.apply(old);raise
            self.file=p if isinstance(p,Path) else None
            if p=='new':self.file=Path('未命名.blws')
            if isinstance(p,Path):self.remember(p)
            self.saved=self.snap() if p!='new' else None;self.title(p=='new');self.layout.checkpoint();self.layout.undo_stack.clear()
        except Exception as ex:QMessageBox.warning(w,'未切换工作区',str(ex))
        finally:w.autosave.stop()
    def apply(self,obj):
        w=self.w;a=w.engine
        if obj['main']:
            if not a.load(obj['main']):raise ValueError('主库加载失败')
        else:
            a.clear();a.db={};a.db_path='';a.sender.database('');a.rebuild();a.left.setWindowTitle('未绑定主库')
        for k in list(w.views):w.destroy_view(k)
        w.bus.cfg=copy.deepcopy(obj['sim'] or self.default['sim']);w.signal_files={};w.bus.maps.clear();self.last=None;self.recent.clear();self.logs.history.clear();w.ch.profiles={p['channel']:Profile(**p) for p in obj['profiles']};w.rebuild_hw()
        for s in obj['views']:w.new(s['kind'],s)
        if not w.views:w.defaults()
        w.serial=max(int(k[4:]) for k in w.views);w.restoreGeometry(QByteArray.fromHex(obj['geometry'].encode()))
        if obj['layout'] and not w.restoreState(QByteArray.fromHex(obj['layout'].encode()),9):raise ValueError('布局无效')
        self.set_pins(obj['pins']);w.sync()
    def dbc(self,path=None):
        w=self.w;p=path or QFileDialog.getOpenFileName(w,'绑定 DBC','','DBC (*.dbc)')[0]
        if not p:return
        active={k:s for k,s in w.ch.sessions.items() if s.ready and not s.done.is_set() and not s.error}
        if not active:return w.engine.load(p)
        keys=list(active);main=False
        if len(keys)>1:
            d=QDialog(w);d.setWindowTitle('选择绑定通道 · '+Path(p).name);l=QVBoxLayout(d);opts={k:QCheckBox(k) for k in keys};[l.addWidget(v) for v in opts.values()];check=QCheckBox('同时设为全局主数据库');l.addWidget(check);box=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);box.accepted.connect(d.accept);box.rejected.connect(d.reject);l.addWidget(box)
            if not d.exec():return
            keys=[k for k,b in opts.items() if b.isChecked()];main=check.isChecked()
        try:
            db=parse_dbc(p)[0]
            if not keys and not main:raise ValueError('未选择通道')
            if main and not w.engine.load(p):return
            if any(w.ch.sessions.get(k) is not active[k] or active[k].done.is_set() or not active[k].ready for k in keys):raise ValueError('通道状态变化，请重选')
            for k in keys:
                s=active[k];s.p.dbc=str(p);s.db=db;w.ch.profiles[k]=s.p;w.bus.maps[k]=db
            w.signal_files={};self.profiles();w.bus.changed.emit();w.queue_save()
            for d in w.views.values():d.widget().dirty=True
            w.statusBar().showMessage('已绑定 '+', '.join(keys)+f' · {len(db)} 条报文',6000)
        except Exception as ex:QMessageBox.warning(w,'绑定失败',str(ex))
    def capture(self,v,ix):
        if v.kind:
            a=v.grid.itemFromIndex(ix);a=a.parent() or a
            if not hasattr(a,'frame_ref'):return
            src,f=a.frame_ref
        elif 0<=ix.row()<len(v.snapshot):k,f,_=v.snapshot[ix.row()];src=k[0]
        else:return
        self.last=(src,f,v.database(src));self.recent=([self.last]+self.recent)[:20];self.w.statusBar().showMessage(self.label(self.last),4000);return self.last
    def label(self,r):
        src,f,_=r;return f'{src} · 0x{f.aid:X} · {"EXT" if f.ext else "STD"} {"FD" if f.fd else "CAN"} · {f.dlc} B · {f.ts:.6f}s'
    def analysis(self,a):
        if not a.current:return
        f=a.frames[a.workspace.row] if a.workspace.log_mode and 0<=a.workspace.row<len(a.frames) else None
        return ('日志' if f else '手动',replace(f,data=a.data,dlc=len(a.data)) if f else Frame(0,a.current[0],a.data,a.current[1],len(a.data)>8),a.db)
    def pick(self,t,dbc,n):
        if n==1:return self.get_frame(t,dbc,'main')
        data=self.recent[:] if n==3 else [r for r in (self.analysis(a) for a in self.w.extra) if r] if n==2 else [(k[0],f,d.widget().database(k[0])) for d in self.w.views.values() if d.widget().kind<2 for k,f,_ in d.widget().snapshot]
        if not data:return t.status.setText('没有可取的数据，请先选中一帧')
        labels=[f'{i+1}. '+self.label(r) for i,r in enumerate(data)];s,ok=QInputDialog.getItem(t,'选择报文','只填入，不会发送',labels,0,False)
        if ok:self.get_frame(t,dbc,data[labels.index(s)])
    def get_frame(self,t,dbc,r=None):
        try:
            r=self.analysis(self.w.engine) if r=='main' else r or self.last or self.analysis(self.w.engine)
            if not r:raise ValueError('请先点击 CAN 报文或在「来源」中选取')
            src,f,db=r
            if f.remote or t.active or t.editor.pending:raise ValueError('远程帧或运行中任务不可取帧')
            if not dbc:t.editor.use_frame(f)
            else:
                key=f.aid,f.ext
                if not db or key not in db:raise ValueError('源报文无匹配 DBC')
                decode_message(f.data,db[key]);x=replace(f,ts=0,channel=0,rx=False)
                if fingerprint(db)!=fingerprint(t.w.db):t.w.install(db,'来源数据库')
                for i,old in enumerate(t.frames):
                    if (old.aid,old.ext)==key:
                        if old.data!=x.data or old.fd!=x.fd or old.brs!=x.brs:
                            ch,ok=QInputDialog.getItem(t,'同号报文','选择处理方式',['仅定位，保留原值','更新为快照','新建任务页'],0,False)
                            if not ok:return
                            if ch.startswith('新建'):return self.get_frame(t.window().add(),True,r)
                            if ch.startswith('仅'):t.grid.selectRow(i);t.select(i);return t.status.setText('已定位，保留原值')
                            t.frames[i]=x;t.grid.item(i,4).setText(x.data.hex(' ').upper());t.grid.item(i,3).setText(str(x.dlc))
                        t.grid.selectRow(i);t.select(i);break
                else:t.append(x,max(10,db[key]['cycle_ms'] or 100),1,False)
            t.status.setText(self.label(r)+' · 已取帧，未发送')
        except Exception as ex:t.status.setText(str(ex))
    def eventFilter(self,o,e):
        if e.type() in (QEvent.DragEnter,QEvent.DragMove,QEvent.Drop) and self.drag and e.source() is self.drag[0]:
            e.setDropAction(Qt.CopyAction);e.accept()
            if e.type()==QEvent.Drop:self.get_frame(*o.destination,self.drag[1])
            return True
        return False

