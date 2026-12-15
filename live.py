from ui.signal_picker import SignalTree,targets,bind,destination
from core.precision import text,raw_display,details
from ui.wide import show_value
from display import data_font,step
from base9 import *
from PySide6.QtWidgets import QFileDialog,QStyledItemDelegate,QStyle,QStyleOptionViewItem,QScrollArea,QSizePolicy
from core.logs import Frame
from PySide6.QtCore import QByteArray
from core.codec import decode_message
from core.dbc import parse_dbc
from ui.widgets import Grid,Trace
from collections import deque,defaultdict
from dataclasses import replace
import re,csv

class Hub(SimBus):
    def __init__(self):
        super().__init__();self.maps={};self.sources=set(CHANNELS);self.buffer=[];self.db=parse_dbc(ROOT/'样例/工程验证.dbc')[0];self.clock=QTimer(self);self.clock.timeout.connect(self.flush);self.clock.start(50)
    def send(self,src,frames,db=None):
        new=src not in self.sources;self.sources.add(src);self.maps[src]=db or {}
        if new:self.changed.emit()
        if frames:self.batch.emit((src,frames))
    def replay(self,f):self.buffer.append(f)
    def flush(self):
        b,self.buffer=self.buffer,[];groups=defaultdict(list)
        for f in b:groups[f.channel].append(f)
        for i,frames in groups.items():self.send('回放 CH'+str(i+1),frames,self.engine.db)
    def tick(self):
        self.n+=1
        for ch in sorted(self.online):
            i=CHANNELS.index(ch);v=round(850+250*math.sin(self.n/16+i));ts=time.time();self.send(ch,[Frame(ts,532,v.to_bytes(2,'little')+(1200+v).to_bytes(2,'little')+bytes([3,1,138,self.n%16]),channel=i,fd='FD' in self.cfg.get(ch,'FD')),Frame(ts,769,bytes([1,135+i,self.n%256,0,0,0,0,0]),channel=i,fd='FD' in self.cfg.get(ch,'FD'))],self.db)

class HexPaint(QStyledItemDelegate):
    def paint(self,p,opt,ix):
        o=QStyleOptionViewItem(opt);self.initStyleOption(o,ix);s=o.text;o.text='';o.widget.style().drawControl(QStyle.CE_ItemViewItem,o,p,o.widget);p.save();p.setClipRect(o.rect);font=data_font(o.widget);p.setFont(font);fm=p.fontMetrics();advance=fm.horizontalAdvance('FF ');baseline=o.rect.top()+(o.rect.height()-fm.height())//2+fm.ascent();x=o.rect.left()+4;prev=self.parent().prior.get(ix.row(),b'')
        for j,b in enumerate(s.split()):
            p.setPen(QColor('#1084ef') if j<len(prev) and b!=f'{prev[j]:02X}' else o.palette.text().color());p.drawText(x,baseline,b);x+=advance
        p.restore()

class View(QWidget):
    def __init__(self,w,kind,s):
        super().__init__();self.host=w;self.bus=w.bus;self.kind=kind;self.db=None;self.path=s.get('dbc','');self.err='';self.watch=set(s.get('watch',[]));self.pins=set(s.get('pins',[]));self.hidden_ids=set(s.get('exclude',[]));self.plots={};self.snapshot=[];self.prior={};self.baseline=None
        if self.path:
            try:self.db=parse_dbc(self.path)[0]
            except Exception:self.err='库失效，请重新选择';self.db={}
        l=QVBoxLayout(self);l.setContentsMargins(4,3,4,3);l.setSpacing(3);self.channel=combo(['全部通道']);self.channel.setMinimumContentsLength(8);self.channel.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.channel.setMaximumWidth(185);self.channel.addItems(sorted(self.bus.sources|({s.get('channel','全部通道')}-{'全部通道'})));self.channel.setCurrentText(s.get('channel','全部通道'));self.mode=combo(['更新显示','逐帧显示']);self.mode.setCurrentIndex(s.get('mode',0));self.query=QLineEdit(s.get('filter',''));self.query.setPlaceholderText('ID、范围或名称');self.query.setMaximumWidth(160);self.query.setClearButtonEnabled(True);self.pause=button('暂停',self.freeze);self.pause.setCheckable(True);self.follow=QCheckBox('滚动');self.follow.setChecked(s.get('scroll',True));self.direction=combo(['收发','Rx','Tx']);self.format=combo(['帧型','STD','EXT','CAN','FD']);self.direction.setCurrentText(s.get('dir','收发'));self.format.setCurrentText(s.get('fmt','帧型'));self.actions=QPushButton('操作');m=QMenu(self);self.actions.setMenu(m)
        for title,fn in [('绑定独立 DBC…',self.bind),('跟随来源数据库',lambda:self.setdb('')),('过滤设置…',self.filters),('重置过滤',self.reset_filter),('导出当前显示 CSV…',self.export),('复制本视图',lambda:w.new(kind,self.state()))]:m.addAction(title,fn)
        if kind in (2,3):m.addAction('选择关注信号…',self.choose)
        row(l,self.channel,self.mode if kind==0 else self.direction,self.query,None,self.actions,self.pause,button('清空',self.clear))
        if kind==0:
            t=self.grid=Grid('通道 ID 长度 DATA 时间(s) 方向 帧型 次数 周期ms 报文');t.verticalHeader().setDefaultSectionSize(23);t.horizontalHeader().setStretchLastSection(False);t.horizontalHeader().setSectionsMovable(True);t.setProperty('hexColumn',3);t.setItemDelegateForColumn(3,HexPaint(self));t.setWordWrap(False)
            for i,x in enumerate([126,82,46,246,144,48,102,64,80,145]):t.setColumnWidth(i,x)
            t.doubleClicked.connect(lambda ix:self.inspect(ix.row()));t.setContextMenuPolicy(Qt.CustomContextMenu);t.customContextMenuRequested.connect(self.context);m.addAction('展开 64 字节',lambda:t.setColumnWidth(3,64*step(t)+10));m.addAction('紧凑 DATA',lambda:t.setColumnWidth(3,8*step(t)+10))
        elif kind==2:
            t=self.grid=QScrollArea();t.setWidgetResizable(True);body=QWidget();t.setWidget(body);self.lines=QVBoxLayout(body);self.lines.addStretch()
        else:
            t=self.grid=SignalTree();t.setAlternatingRowColors(True);t.setHeaderLabels(['通道 · 报文 / 信号','ID / Raw','物理值','单位','枚举 / DATA','时间(s)']);t.setColumnWidth(0,268);t.setColumnWidth(4,220);t.itemDoubleClicked.connect(self.to_plot);t.setContextMenuPolicy(Qt.CustomContextMenu);t.customContextMenuRequested.connect(self.signal_menu)
        if kind==1:t.pressed.connect(lambda ix:w.studio.capture(self,ix) if hasattr(w,'studio') else None)
        m.addAction('保存显示报文…',lambda:w.studio.logs.export(self))
        if kind==0:
            from ui.studio import drag_grid
            drag_grid(w,self)
        l.addWidget(t,1);self.info=QLabel();self.info.setMinimumWidth(1);self.info.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);row(l,self.info,None,*([self.follow] if kind==0 else [button('选择信号',self.choose)] if kind==2 else [button('展开',t.expandAll),button('折叠',t.collapseAll)]));self.clear();self.channel.currentIndexChanged.connect(self.clear);self.mode.currentIndexChanged.connect(self.clear);self.query.textChanged.connect(self.clear);self.direction.currentIndexChanged.connect(self.clear);self.format.currentIndexChanged.connect(self.clear);self.bus.batch.connect(self.receive);self.bus.changed.connect(self.status);self.timer=QTimer(self);self.timer.timeout.connect(self.render);self.timer.start(110)
        if kind==0 and s.get('header'):t._dpi_cols=s.get('scale',1.0);t._dpi_data_width=s.get('advance');t.horizontalHeader().restoreState(QByteArray.fromHex(s['header'].encode()))
        if kind==0:
            self.time_mode=combo(['时间戳','相对秒','时分秒']);self.time_mode.setCurrentIndex(s.get('clock',0));self.time_mode.currentIndexChanged.connect(lambda *_:setattr(self,'dirty',True));l.itemAt(2).layout().insertWidget(1,self.time_mode)
            cols=m.addMenu('显示列')
            for i,h in enumerate(t.store.headers):
                a=cols.addAction(h);a.setCheckable(True);a.setChecked(not t.isColumnHidden(i));a.toggled.connect(lambda on,j=i:t.setColumnHidden(j,not on))
    def dispose(self):self.timer.stop()
    def state(self):return dict(kind=self.kind,channel=self.channel.currentText(),filter=self.query.text(),mode=self.mode.currentIndex(),dbc=self.path,watch=list(self.watch),dir=self.direction.currentText(),fmt=self.format.currentText(),scroll=self.follow.isChecked(),pins=list(self.pins),exclude=list(self.hidden_ids),scale=getattr(self.grid,'_dpi_cols',1.0),advance=getattr(self.grid,'_dpi_data_width',None),header=bytes(self.grid.horizontalHeader().saveState().toHex()).decode() if not self.kind else '',clock=self.time_mode.currentIndex() if not self.kind else 0)
    def bind(self):
        p=QFileDialog.getOpenFileName(self,'绑定此视图的数据库','','DBC (*.dbc)')[0]
        if p:self.setdb(p)
    def setdb(self,p):
        try:db=parse_dbc(p)[0] if p else None
        except Exception as e:return QMessageBox.warning(self,'无法加载',str(e))
        self.db=db;self.path=str(p);self.err='';self.clear()
    def filters(self):
        d=QDialog(self);d.setWindowTitle('视图过滤');l=QFormLayout(d);a=combo([self.direction.itemText(i) for i in range(3)]);b=combo([self.format.itemText(i) for i in range(5)]);a.setCurrentIndex(self.direction.currentIndex());b.setCurrentIndex(self.format.currentIndex());q=QLineEdit(self.query.text());l.addRow('方向',a);l.addRow('帧型',b);l.addRow('HEX：214,300-3FF 或名称',q);l.addRow(button('应用',d.accept))
        if d.exec():self.direction.setCurrentIndex(a.currentIndex());self.format.setCurrentIndex(b.currentIndex());self.query.setText(q.text())
    def reset_filter(self):self.hidden_ids.clear();self.query.clear();self.direction.setCurrentIndex(0);self.format.setCurrentIndex(0);self.clear()
    def choose(self):
        text,ok=QInputDialog.getText(self,'信号名（英文逗号隔开）','空白：监控全部，曲线默认前 4 路',text=','.join(sorted(self.watch)))
        if ok:self.watch={x.strip() for x in text.split(',') if x.strip()};self.clear()
    def status(self):
        for c in sorted(self.bus.sources):
            if self.channel.findText(c)<0:self.channel.addItem(c)
        sources=[self.channel.currentText()] if self.channel.currentIndex() else list(self.starts)
        labels=set()
        for src in sources:
            if src.startswith('PCAN_'):
                s=getattr(getattr(self.host,'ch',None),'sessions',{}).get(src)
                active=s and s.ready and not s.done.is_set() and not s.error
                labels.add(('在线' if self.sessions_seen.get(src) is s else '在线 · 等待新帧') if active else '未连接')
                if src in self.starts and (not active or self.sessions_seen.get(src) is not s):labels.add('历史缓存')
            elif src.startswith('回放'):labels.add('离线回放')
            elif src in CHANNELS:labels.add('模拟' if src in self.bus.online else '模拟已停' if src not in self.starts else '模拟历史')
            else:labels.add('离线')
        state=('冻结 · ' if self.pause.isChecked() else '')+(' / '.join(sorted(labels)) or '等待数据')
        msg=f'{state} · 匹配 {self.count} 帧 · {self.err or Path(self.path).name or "跟随来源 DBC"} · {self.direction.currentText()} {self.format.currentText()} · 屏蔽 {len(self.hidden_ids)}';self.info.setText(msg);self.info.setToolTip(msg+'\n'+self.path)
    def freeze(self):self.pause.setText('继续' if self.pause.isChecked() else '暂停');self.dirty=True;self.status()
    def clear(self,*_):
        self.sessions_seen={};self.starts={};self.count=0;self.latest={};self.trace=deque(maxlen=800);self.nodes={};self.dirty=True;self.snapshot=[];self.prior={};self.baseline=None;self.totals=defaultdict(int);self.period={};self.prev={};self.status()
        if not self.kind:self.grid.store.replace([])
        elif self.kind==2:
            for label,t in self.plots.values():label.deleteLater();t.deleteLater()
            self.plots.clear()
        else:self.grid.clear()
    def database(self,src):return self.db if self.db is not None else self.bus.maps.get(src,{})
    def receive(self,payload):
        src,frames=payload
        if self.channel.currentIndex() and self.channel.currentText()!=src:return
        db=self.database(src);q=self.query.text().strip().lower();ranges=[]
        if q and re.fullmatch(r'(?:0x)?[a-f0-9]{1,8}(?:-(?:0x)?[a-f0-9]{1,8})?(?:,(?:0x)?[a-f0-9]{1,8}(?:-(?:0x)?[a-f0-9]{1,8})?)*',q):
            for a in q.split(','):ranges.append((int(a.split('-')[0],16),int(a.split('-')[-1],16)))
        direction=self.direction.currentIndex();fmt=self.format.currentIndex();trace=not self.kind and self.mode.currentIndex();ts=time.monotonic()
        for f in frames:
            if direction and direction!=(1 if f.rx else 2):continue
            if fmt and fmt not in ((2 if f.ext else 1),(4 if f.fd else 3)):continue
            if f.aid in self.hidden_ids:continue
            if ranges and not any(a<=f.aid<=b for a,b in ranges):continue
            if q and not ranges:
                msg=db.get((f.aid,f.ext),{});names=[msg.get('name','')]+[x['name'] for x in msg.get('signals',[])]
                if not any(q in n.lower() for n in names):continue
            if hasattr(self.host,'studio'):self.host.studio.logs.filtered(self,src,f)
            k=(src,f.aid,f.ext,f.rx,f.fd,f.remote);self.count+=1;self.totals[k]+=1;old=self.latest.get(k)
            if old:self.prev[k]=old[1].data;self.period[k]=(f.ts-old[1].ts)*1000
            if not old and len(self.latest)>=5000:
                z=next(iter(self.latest));self.latest.pop(z);self.totals.pop(z,None);self.prev.pop(z,None);self.period.pop(z,None);self.err='聚合限 5000 项，已淘汰旧键'
            if src.startswith('PCAN_'):self.sessions_seen[src]=getattr(getattr(self.host,'ch',None),'sessions',{}).get(src)
            self.starts.setdefault(src,f.ts);self.latest[k]=(k,f,ts);self.dirty=True
            if trace:self.trace.append((k,f,ts))
    def render(self):
        if self.pause.isChecked() or not self.isVisible() or not self.dirty:return
        self.dirty=False;self.status();g=self.grid;trace=not self.kind and self.mode.currentIndex();items=list(self.trace) if trace else list(self.latest.values());out=[];self.prior={};seen=set();self.snapshot=items
        if self.pins and not trace:items.sort(key=lambda z:z[1].aid not in self.pins)
        for r,(k,f,ts) in enumerate(items):
            src=k[0];m=self.database(src).get((f.aid,f.ext));name=m['name'] if m else '—';aid=f'{f.aid:08X}' if f.ext else f'{f.aid:03X}';data=f.data.hex(' ').upper();stamp=f'{f.ts:.6f}';dr='Rx' if f.rx else 'Tx';typ=('EXT' if f.ext else 'STD')+(' FD' if f.fd else ' CAN')+(' BRS' if f.brs else '')+(' RTR' if f.remote else '')
            if not self.kind:
                clock=self.time_mode.currentIndex()
                if clock==1:stamp=f'{f.ts-self.starts[src]:.6f}'
                if clock==2:
                    try:stamp=time.strftime('%H:%M:%S',time.localtime(f.ts))+f'.{int(f.ts*1000)%1000:03}'
                    except (OSError,ValueError,OverflowError):pass
                if not trace:self.prior[r]=self.prev.get(k,b'')
                out.append((src,aid,f.dlc,data,stamp,dr,typ,self.totals[k] if not trace else '—',round(self.period[k],3) if k in self.period and not trace else '—',name));continue
            try:signals=decode_message(f.data,m) if m and not f.remote else []
            except (ValueError,KeyError,IndexError):signals=[];name+=' · 长度或定义不符'
            parent=g
            if self.kind==1:
                parent=self.node(k,g,[f'{src} · {dr} · {name}',aid,typ,'',data,stamp]);parent.frame_ref=(src,f);seen.add(k)
            for s,raw,x in signals:
                n=s['name'];sk=k+(n,);unit=s['unit'];tag=f'{src} · {aid} {dr} · {n}'
                if self.watch and n not in self.watch:continue
                if self.kind==2:
                    if sk not in self.plots:
                        if len(self.plots)>=4:continue
                        label=QLabel();t=Trace();self.lines.insertWidget(self.lines.count()-1,label);self.lines.insertWidget(self.lines.count()-1,t);self.plots[sk]=(label,t)
                    label,t=self.plots[sk]
                    if getattr(t,'stamp',None)!=ts:t.stamp=ts;t.samples=(t.samples+[x])[-200:];t.update();label.setText(f'{tag}  {text(x)} {unit} · 最近 200 个刷新采样点')
                else:
                    node=self.node(sk,parent,[n if self.kind==1 else tag,raw_display(s,raw),text(x),unit,str(s['enums'].get(raw,'')),stamp]);node.setData(0,Qt.UserRole,(src,n));seen.add(sk);node._value=(s,raw,x);node.binding=bind(src,(f.aid,f.ext),f.rx,self.database(src),s,self.path)
                    if s['length']>64:node.setToolTip(1,details(s,raw,x));node.setToolTip(2,text(x))
        if not self.kind:
            y=g.verticalScrollBar().value();g.store.replace(out)
            if self.follow.isChecked() and trace:g.scrollToBottom()
            else:g.verticalScrollBar().setValue(y)
        elif self.kind!=2:
            for k in sorted(set(self.nodes)-seen,key=len,reverse=True):
                a=self.nodes.pop(k);p=a.parent()
                if p:p.removeChild(a)
                else:g.takeTopLevelItem(g.indexOfTopLevelItem(a))
    def node(self,k,parent,values):
        if k not in self.nodes:self.nodes[k]=QTreeWidgetItem(parent);self.nodes[k].setExpanded(True)
        a=self.nodes[k]
        for i,v in enumerate(values):a.setText(i,v)
        return a
    def to_plot(self,a,*_):self.link(a,2)
    def link(self,a,kind):
        if hasattr(a,'binding'):destination(self.host,kind).add([a.binding])
    def signal_menu(self,pt):
        a=self.grid.itemAt(pt);m=QMenu(self)
        if a and hasattr(a,'binding'):
            values=[x.binding for x in self.grid.selectedItems() if hasattr(x,'binding')] if a.isSelected() else [a.binding]
            targets(m,self.host,lambda dest:dest.add(values));v=a._value
            m.addAction('查看 HEX / DEC / BIN',lambda:show_value(self,*v));m.addAction('复制完整 Raw',lambda:QApplication.clipboard().setText(raw_display(v[0],v[1])));m.addAction('复制实际值',lambda:QApplication.clipboard().setText(text(v[2])))
        else:
            first=a.child(0) if a and a.childCount() else None
            if first and hasattr(first,'binding'):
                b=first.binding;db=self.database(b.src);targets(m,self.host,lambda dest:dest.choose(source=b.src,preset=(b.aid,b.ext),rx=b.rx,db=db,path=self.path))
            else:targets(m,self.host,lambda dest:dest.choose(db=self.db,path=self.path))
        m.exec(self.grid.viewport().mapToGlobal(pt));m.deleteLater()
    def inspect(self,r):
        if 0<=r<len(self.snapshot):
            k,f,_=self.snapshot[r];self.host.inspect_frame(f,self.database(k[0]))
    def context(self,pt):
        r=self.grid.indexAt(pt).row()
        if not 0<=r<len(self.snapshot):return
        k,f,_=self.snapshot[r];db=self.database(k[0]);m=QMenu(self);data=f.data.hex(' ').upper();copy=QApplication.clipboard().setText
        targets(m,self.host,lambda dest:dest.choose(source=k[0],preset=(f.aid,f.ext),rx=f.rx,db=db,path=self.path))
        m.addSeparator()
        def exclude():self.hidden_ids.add(f.aid);self.clear()
        def pin():self.pins.symmetric_difference_update([f.aid]);self.dirty=True
        def compare():
            if self.baseline is None:return QMessageBox.information(self,'对比','请先设为基准')
            a=self.baseline.data;b=f.data;QMessageBox.information(self,'逐字节差异', '\n'.join(f'B{i}: {a[i:i+1].hex() or "—"} → {b[i:i+1].hex() or "—"}' for i in range(max(len(a),len(b))) if a[i:i+1]!=b[i:i+1]) or 'DATA 相同')
        for title,fn in [('复制 ID',lambda:copy(hex(f.aid))),('复制 DATA',lambda:copy(data)),('复制 ID + DATA',lambda:copy(hex(f.aid)+' '+data)),('仅显示此 ID',lambda:self.query.setText(hex(f.aid))),('屏蔽此 ID',exclude),('置顶 / 取消置顶',pin),('设为基准',lambda:setattr(self,'baseline',f)),('与基准比较',compare),('解析快照',lambda:self.host.inspect_frame(f,db)),('加入普通发送…',lambda:self.host.route(f,False,db)),('加入 DBC 发送…',lambda:self.host.route(f,True,db))]:m.addAction(title,fn)
        m.exec(self.grid.viewport().mapToGlobal(pt))
    def export(self):
        p=QFileDialog.getSaveFileName(self,'新建 CSV','','CSV (*.csv)')[0]
        if not p:return
        try:
            with open(p,'x',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f)
                if not self.kind:w.writerow(self.grid.store.headers);w.writerows(self.grid.store.rows)
                elif self.kind==2:
                    for label,t in self.plots.values():w.writerow([label.text(),*t.samples])
                else:
                    w.writerow(['通道','ID','名称','Raw','物理值','单位','枚举','时间'])
                    for k,a in self.nodes.items():
                        if len(k)==7:w.writerow([k[0],hex(k[1]),k[-1],*[a.text(i) for i in range(1,6)]])
        except Exception as e:QMessageBox.warning(self,'导出失败',str(e))
