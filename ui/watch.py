from .signal_picker import *
from .signal_plot import Chart
from PySide6.QtWidgets import QStyle,QFrame
from PySide6.QtCore import QSignalBlocker,QByteArray
from core.precision import details
import csv


class Watch(QWidget):
    def __init__(self,host,kind,state):
        super().__init__();self.host=host;self.kind=kind;self.bus=host.bus;self.cap=Capture(host,kind==2);self.plots=self.cap.items;self.rows={};self.loading=False;self.dirty=True;self.count=0;self.shortcuts=[];self.last_render=0;self.preview_source=state.get('channel','');self.setAcceptDrops(True);self.frozen={};self.setFocusPolicy(Qt.StrongFocus)
        l=QVBoxLayout(self);l.setContentsMargins(4,3,4,3);l.setSpacing(3);self.pause=button('暂停',self.freeze);self.pause.setCheckable(True);self.query=QLineEdit();self.query.setPlaceholderText('搜索已添加信号 / 帧 / 通道');self.query.setClearButtonEnabled(True);self.query.setMinimumWidth(40);self.query.setMaximumWidth(260);self.query.textChanged.connect(self.filter);self.more=QPushButton('更多 ▾');self.more.clicked.connect(lambda:self.menu(self.more.mapToGlobal(QPoint(0,self.more.height()))));self.plus=button('＋ 添加信号',self.choose);self.plus.setStyleSheet('background:#1266ad;color:white;padding:4px 9px');row(l,self.plus,button('移除',self.remove),button('↑',lambda:self.move_rows(-1)),button('↓',lambda:self.move_rows(1)),self.query,None,self.pause,button('清空数据',self.clear),self.more)
        self.mode=combo(['叠加 · 双轴','分组','独立','3D 瀑布','同单位共轴']);self.span=QSpinBox();self.span.setRange(1,3600);self.span.setSuffix(' s');self.span.setValue(int(state.get('span',10)));self.mode.setCurrentIndex(int(state.get('style',0)));self.mode.currentIndexChanged.connect(self.redraw);self.span.valueChanged.connect(self.redraw);self.grid=t=SignalTree();t.setSelectionMode(QAbstractItemView.ExtendedSelection);t.setAcceptDrops(False);t.viewport().setAcceptDrops(False);t.setRootIsDecorated(False);t.setUniformRowHeights(True);t.setAlternatingRowColors(True);t.setHeaderLabels(['✓','信号','实际值','单位','状态','通道','帧 ID','报文名称','方向','Raw','分组','时间 s','采样数']);t.header().setStretchLastSection(False);t.header().setSectionsMovable(True);t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.setContextMenuPolicy(Qt.CustomContextMenu);t.customContextMenuRequested.connect(lambda pt:self.menu(t.viewport().mapToGlobal(pt)));t.itemChanged.connect(self.checked);t.itemDoubleClicked.connect(lambda a,col:self.value(a.binding.key));t.viewport().installEventFilter(self)
        for i,width in enumerate([36,172,100,60,90,120,95,157,55,135,72,144,72]):t.setColumnWidth(i,width)
        if kind==2:
            self.cursor=QLabel();self.cursor.setMinimumWidth(10);self.cursor.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);row(l,self.mode,self.span,button('＋',lambda:self.span.setValue(self.span.value()//2)),button('－',lambda:self.span.setValue(self.span.value()*2)),button('自适应',self.auto),button('详情',lambda:self.chart.detail()),button('仅选/全部',self.focus_curves),self.cursor);self.split=QSplitter(Qt.Horizontal);l.addWidget(self.split,1);self.split.addWidget(t);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.NoFrame);self.chart=Chart(self);self.chart.angle=state.get("angle",28);self.chart.depth=state.get("depth",36);scroll.setWidget(self.chart);scroll.setAcceptDrops(False);scroll.viewport().setAcceptDrops(False);self.split.addWidget(scroll);self.split.setSizes(state.get('sizes',[338,780]));self.chart.installEventFilter(self);self.chart.setContextMenuPolicy(Qt.NoContextMenu);self.chart.customContextMenuRequested.connect(lambda pt:self.menu(self.chart.mapToGlobal(pt)));self.cursor_text()
        else:l.addWidget(t,1)
        self.info=QLabel();self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);self.info.setMinimumHeight(22);l.addWidget(self.info)
        for seq,fn in [('Alt++',self.choose),('Alt+=',self.choose),('Del',self.remove),('Alt+Up',lambda:self.move_rows(-1)),('Alt+Down',lambda:self.move_rows(1)),('Ctrl+F',lambda:self.query.setFocus())]:
            a=QShortcut(QKeySequence(seq),self);a.setContext(Qt.WidgetWithChildrenShortcut);a.activated.connect(fn);self.shortcuts.append(a)
        self.bus.batch.connect(self.receive);self.bus.changed.connect(self.status);self.timer=QTimer(self);self.timer.timeout.connect(self.render);self.timer.start(110);self.cap.add([Binding.load(x) for x in state.get('bindings',[])],True);self.rebuild()
        self.previous=state.get('picker',{});self._ready=True
        if state.get('columns'):self.grid.header().restoreState(QByteArray.fromHex(state['columns'].encode()))
        self.query.setText(state.get('search',''))
        self.grid.header().sectionMoved.connect(self.remember);self.grid.header().sectionResized.connect(self.remember)
        self.mode.currentIndexChanged.connect(self.remember);self.span.valueChanged.connect(self.remember);self.query.textChanged.connect(self.remember)
        if self.kind==2:self.split.splitterMoved.connect(self.remember)
    def remember(self,*_):
        if getattr(self,'_ready',False):self.host.queue_save()
    def preferred(self):
        if self.grid.currentItem():return self.grid.currentItem().binding.src
        if self.preview_source and self.preview_source!='全部通道':return self.preview_source
        active=list(self.host.ch.sessions) if hasattr(self.host,'ch') else []
        return (active or sorted(self.bus.online) or available_sources(self.host))[0]
    def focus_curves(self):self.chart.highlight=not self.chart.highlight;self.redraw()
    def state(self):return dict(angle=self.chart.angle if self.kind==2 else 28,depth=self.chart.depth if self.kind==2 else 36,kind=self.kind,picker=getattr(self,'previous',{}),columns=bytes(self.grid.header().saveState().toHex()).decode(),search=self.query.text(),bindings=[t.b.dump() for t in self.cap.items.values()],style=self.mode.currentIndex(),span=self.span.value(),sizes=self.split.sizes() if self.kind==2 else [])
    def dispose(self):self.timer.stop()
    def eventFilter(self,obj,e):
        if e.type()==QEvent.MouseButtonDblClick and e.button()==Qt.LeftButton and obj is self.grid.viewport() and not self.grid.itemAt(e.position().toPoint()):
            QTimer.singleShot(0,self,self.choose);return True
        return super().eventFilter(obj,e)
    def dragEnterEvent(self,e):
        if e.mimeData().hasFormat(MIME) and getattr(e.source(),'_drag_entries',[]):e.setDropAction(Qt.CopyAction);e.accept()
        else:e.ignore()
    dragMoveEvent=dragEnterEvent
    def dragLeaveEvent(self,e):e.accept()
    def dropEvent(self,e):
        if e.mimeData().hasFormat(MIME) and getattr(e.source(),'_drag_entries',[]):self.add(e.source()._drag_entries);e.setDropAction(Qt.CopyAction);e.accept()
        else:e.ignore()
    def choose(self,**kw):
        dlg=Picker(self,**kw);dlg.exec();dlg.deleteLater()
    def selected(self):return [it.binding.key for it in self.grid.selectedItems() if not it.isHidden()]
    def add(self,entries,restore=False):
        try:n=self.cap.add([replace(b) for b in entries],restore)
        except ValueError as ex:QMessageBox.warning(self,'添加失败',str(ex));return False
        self.query.clear();self.rebuild();self.host.statusBar().showMessage(f'新增 {n} 个信号，忽略重复 {len(entries)-n} 个',3500);return True
    def rebuild(self):
        chosen=set(self.selected());self.loading=True;self.grid.clear();self.rows.clear()
        for k,t in self.cap.items.items():
            b=t.b;it=QTreeWidgetItem(self.grid,['',b.name,'—',b.unit,'等待数据',b.src,b.label,b.message,b.direction,'—',b.group,'—','0']);it.binding=b;it.setCheckState(0,Qt.Checked if b.enabled else Qt.Unchecked);it.setForeground(1,QColor(b.color));it.setToolTip(1,f'{b.src} · {b.label} {b.direction} · {b.message} · {b.name}\n{b.path or "跟随通道或主库"} · {b.mux}');it.setSelected(k in chosen);self.rows[k]=it
        self.frozen={k:t for k,t in self.frozen.items() if k in self.cap.items};self.loading=False;self.filter();self.render(True);self.remember()
    def checked(self,it,col):
        if self.loading or col!=0:return
        b=it.binding;b.enabled=it.checkState(0)==Qt.Checked;self.frozen.pop(b.key,None);self.cap.items[b.key].reset();self.cap.reindex();self.redraw();self.remember()
    def enable(self,on,all_items=False):
        for k in list(self.cap.items) if all_items else self.selected():
            t=self.cap.items[k]
            if t.b.enabled!=on:t.b.enabled=on;t.reset();self.frozen.pop(k,None)
        self.cap.reindex();self.rebuild()
    def remove(self):
        for k in self.selected():del self.cap.items[k]
        self.cap.reindex();self.rebuild()
    def move_rows(self,step):
        sel=set(self.selected());keys=list(self.cap.items)
        for i in (range(1,len(keys)) if step<0 else range(len(keys)-2,-1,-1)):
            if keys[i] in sel and keys[i+step] not in sel:keys[i],keys[i+step]=keys[i+step],keys[i]
        items=self.cap.items;self.cap.items={k:items[k] for k in keys};self.plots=self.cap.items;self.rebuild()
    def filter(self,*_):
        q=self.query.text().strip().casefold()
        for k,it in self.rows.items():
            b=it.binding;it.setHidden(bool(q) and q not in ' '.join((b.name,b.message,b.src,b.label)).casefold())
    def freeze(self):
        if self.kind==2 and not self.pause.isChecked():self.chart.zoom=None
        self.pause.setText('继续' if self.pause.isChecked() else '暂停');self.frozen={}
        if self.pause.isChecked():
            import copy
            for k,t in self.cap.items.items():
                snap=copy.copy(t);snap.points=tuple(t.points);snap.at=time.monotonic();self.frozen[k]=snap
        self.redraw()
    def clear(self):
        for t in self.cap.items.values():t.reset()
        self.frozen.clear();self.count=0
        if self.kind==2:self.chart.reset()
        self.render(True)
    def status(self):self.dirty=True
    def receive(self,payload):
        if not self.cap.index:return
        src,frames=payload;self.cap.batch(src,frames,self.bus.maps.get(src));self.dirty=True
    def redraw(self,*_):self.render(True)
    def render(self,force=False):
        now=time.monotonic()
        if not force and (not self.isVisible() or self.pause.isChecked() or (not self.dirty and now-self.last_render<0.35)):return
        self.last_render=now;self.dirty=False;visible=[];states=defaultdict(int);self.count=0;lost=0
        with QSignalBlocker(self.grid):
            for k,t in self.cap.items.items():
                t.resolve();t=self.frozen.get(k,t);b=t.b;it=self.rows[k];st=t.state(getattr(t,"at",now))
                if b.src.startswith('PCAN_') and st in ('正常','超时','等待数据'):
                    sess=getattr(getattr(self.host,'ch',None),'sessions',{}).get(b.src)
                    if not sess or not sess.ready or sess.done.is_set() or sess.error:st='历史·离线' if t.value else '未连接'
                    elif t.value and getattr(t,'sample_session',None) is not sess:st='历史·待更新'
                states[st]+=1;self.count+=t.count;lost+=t.evicted
                if b.enabled:visible.append(t)
                if t.value:
                    s,r,x=t.value;it.setText(2,text(x));it.setText(9,raw_display(s,r));it.setToolTip(2,text(x));it.setToolTip(9,details(s,r,x) if s['length']>64 else str(r));it.setText(3,str(s['enums'].get(r,b.unit)))
                else:it.setText(2,'—');it.setText(9,'—');it.setToolTip(2,'');it.setToolTip(9,'');it.setText(3,b.unit)
                it.setText(4,st);it.setForeground(4,QColor({'正常':'#119667','超时':'#cf7907','解析异常':'#da4242','定义失效':'#da4242','未激活':'#9564d9'}.get(st,'#788b9c')));it.setText(11,'—' if t.stamp is None else f'{t.stamp:.6f}');it.setText(12,str(t.count))
        if self.kind==2:self.chart.sync(visible);self.cursor_text()
        msg=(f'已添加 {len(self.rows)} · 启用 {len(visible)}   '+ '   '.join(f'{k} {n}' for k,n in states.items()) if self.rows else '右键或双击空白区域添加信号 · 支持跨报文批量勾选')
        if lost:msg+=f' · 滚动淘汰 {lost} 点'
        if self.pause.isChecked():msg+=' · 显示暂停，采样继续'
        self.info.setText(msg);self.info.setToolTip(msg)
    def cursor_text(self):
        a,b=self.chart.cursors
        desc='左键 A · Shift+左键 B' if a is None and b is None else '  '.join(f'{n} {x:.6f}' for n,x in [('A',a),('B',b)] if x is not None)
        if a is not None and b is not None:desc+=f'  Δ {abs(b-a)*1000:.3f} ms'
        if any(v is not None for v in (a,b)) and self.chart.lines:
            desc+='   |   '+self.chart.readout()
        self.cursor.setText(desc);self.cursor.setToolTip(desc)
    def statistics(self):
        keys=self.selected() or list(self.cap.items);lines=[]
        for k in keys:
            t=self.frozen.get(k,self.cap.items[k]);x=[v for stamp,v in t.points if self.chart.start<=stamp<=self.chart.end]
            if not x:continue
            from fractions import Fraction
            avg=sum(map(Fraction,x),Fraction(0))/len(x)
            lines.append(f'{t.b.src} · {t.b.label} · {t.b.name}  n={len(x)}\n最小 {text(min(x))}    最大 {text(max(x))}    均值 {avg}   峰峰值 {Fraction(max(x))-Fraction(min(x))}')
        from PySide6.QtWidgets import QPlainTextEdit
        d=QDialog(self);d.setWindowTitle('当前时间窗口统计 · 均值为精确数值');l=QVBoxLayout(d);box=QPlainTextEdit();box.setReadOnly(True);box.setPlainText('\n\n'.join(lines) or '时间窗口内暂无采样');l.addWidget(box);d.resize(660,370);d.exec();d.deleteLater()
    def auto(self):
        self.chart.fit()
        for t in self.cap.items.values():t.b.limits=[]
        self.redraw();self.remember()
    def value(self,k):
        t=self.cap.items[k]
        if t.value:show_value(self,*t.value)
        else:self.definition(t)
    def definition(self,t):
        b=t.b;s=t.sig;label=f'{b.src} · {b.label} {b.direction}\n{b.message} / {b.name} · {b.mux}\n'
        if s:label+=f"起始 {s['start_bit']} · {s['length']} bit · {'Intel' if s['byte_order'] else 'Motorola'}\n系数 {s['factor']} · 偏移 {s['offset']} · {s['unit']}\n{s.get('comment','')}"
        else:label+='定义失效，请检查来源或重新选择数据库'
        QMessageBox.information(self,'信号定义',label)
    def configure(self,keys,field):
        b=self.cap.items[keys[0]].b;v=getattr(b,field)
        if field=='color':
            c=QColorDialog.getColor(QColor(v),self)
            if not c.isValid():return
            v=c.name()
        elif field=='group':
            v,ok=QInputDialog.getText(self,'曲线组','分组名称',text=v)
            if not ok or not v.strip():return
        elif field=='limits':
            val,ok=QInputDialog.getText(self,'设置纵轴','下限,上限（留空自动）',text=','.join(map(str,v)))
            if not ok:return
            try:v=[float(x.strip()) for x in val.split(',')] if val.strip() else [];Binding.load(dict(b.dump(),limits=v))
            except (TypeError,ValueError):return QMessageBox.warning(self,'量程','请输入有效数值且上限大于下限')
        else:
            v,ok=QInputDialog.getInt(self,'信号设置','超时毫秒（0 不检查）' if field=='timeout' else '线宽',v,0 if field=='timeout' else 1,86400000 if field=='timeout' else 6)
            if not ok:return
        for k in keys:setattr(self.cap.items[k].b,field,v)
        self.rebuild()
    def clear_all(self):
        if self.rows and QMessageBox.question(self,'清除信号','移除全部绑定和曲线历史？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:self.cap.items.clear();self.cap.reindex();self.rebuild()
    def frame_picker(self):
        self.choose(all_frame=True)
    def menu(self,pt):
        keys=self.selected();m=QMenu(self);m.addAction('＋ 添加信号…    Alt++',self.choose);m.addAction('按报文批量添加…',self.frame_picker);m.addAction('移除选中信号    Del',self.remove).setEnabled(bool(keys));m.addSeparator()
        if self.kind==2:m.addAction('当前窗口信号统计',self.statistics);m.addAction('清除游标',lambda:(self.chart.cursors.__setitem__(slice(None),[None,None]),self.chart.update(),self.cursor_text()))
        if keys:
            t=self.cap.items[keys[0]];b=t.b
            for title,fn in [('启用选中',lambda:self.enable(True)),('禁用选中',lambda:self.enable(False)),('上移',lambda:self.move_rows(-1)),('下移',lambda:self.move_rows(1))]:m.addAction(title,fn)
            targets(m,self.host,lambda target:target.add([self.cap.items[k].b for k in keys]),self);m.addSeparator()
            for title,field in [('颜色','color'),('超时阈值','timeout')]+([('线宽','width'),('曲线分组','group'),('纵轴量程','limits')] if self.kind==2 else []):m.addAction(title+'…',lambda _=False,f=field:self.configure(keys,f))
            m.addAction('查看信号定义',lambda:self.definition(t));m.addAction('查看 HEX / DEC / BIN',lambda:self.value(keys[0]));m.addAction('所属报文 / Bit 矩阵',lambda:self.host.inspect_frame(t.frame,t.db)).setEnabled(bool(t.frame and t.sig))
            for title,col in [('复制信号名',1),('复制物理值',2),('复制 Raw',9),('复制报文 ID',6)]:m.addAction(title,lambda _=False,j=col:QApplication.clipboard().setText('\n'.join(self.rows[k].text(j) for k in keys)))
        m.addSeparator();m.addAction('全部启用',lambda:self.enable(True,True));m.addAction('全部禁用',lambda:self.enable(False,True));m.addAction('清除所有信号…',self.clear_all);m.addAction('自适应列宽',lambda:[self.grid.resizeColumnToContents(i) for i in range(self.grid.columnCount())]);columns=m.addMenu('显示列')
        for i in range(1,self.grid.columnCount()):
            act=columns.addAction(self.grid.headerItem().text(i));act.setCheckable(True);act.setChecked(not self.grid.isColumnHidden(i));act.toggled.connect(lambda on,j=i:self.grid.setColumnHidden(j,not on))
        m.addSeparator();m.addAction('新增同类视图',lambda:self.host.new(self.kind));m.addAction('移除此视图',self.close_view);m.addAction('立即保存当前工作区',self.host.save);m.addAction('导入方案…',self.load);m.addAction('匹配方案数据库…',self.attach_db);m.addAction('导出方案…',self.save);m.addAction('导出数据 CSV…',self.export);m.addAction('查找    Ctrl+F',self.query.setFocus);m.addAction('复制此视图',lambda:self.host.new(self.kind,self.state()));m.exec(pt);m.deleteLater()
    def close_view(self):
        key=self.parentWidget().objectName()
        if key in self.host.views and QMessageBox.question(self,'移除视图','移除此视图及其信号配置？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            QTimer.singleShot(0,self.host,lambda:self.host.destroy_view(key) if key in self.host.views else None)
    def dump(self,path):
        obj=dict(self.state(),schema='buslens.watch/1',bindings=[t.b.dump(True) for t in self.cap.items.values()]);obj.pop('picker',None);obj.pop('search',None);obj.pop('columns',None);data=json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)
        with open(path,'x',encoding='utf8') as f:f.write(data)
        if json.loads(Path(path).read_text('utf8'))!=obj:raise ValueError('配置回读不一致')
    def attach_db(self):
        path=QFileDialog.getOpenFileName(self,'匹配并恢复方案中的数据库','','DBC (*.dbc)')[0]
        if not path:return
        try:db=parse_dbc(path)[0]
        except Exception as e:return QMessageBox.warning(self,'无法绑定',str(e))
        sig=fingerprint(db);self.host.signal_files=getattr(self.host,'signal_files',{});self.host.signal_files[path]=db;n=0
        for t in self.cap.items.values():
            if t.b.digest==sig:t.b.path=path;t.resolve();n+=1
        self.redraw();self.remember();self.host.statusBar().showMessage(f'数据库指纹匹配并绑定 {n} 项；其他项未改动',5000)
    def restore_file(self,path):
        if Path(path).stat().st_size>5000000:raise ValueError('配置过大')
        obj=json.loads(Path(path).read_text('utf-8-sig'))
        if not isinstance(obj,dict) or obj.get('schema')!='buslens.watch/1' or not isinstance(obj.get('bindings'),list):raise ValueError('不是有效的 BusLens 监控方案')
        items=[Binding.load(x,True) for x in obj['bindings']];style=obj.get('style',0);span=obj.get('span',10)
        if type(style)!=int or style not in range(5) or type(span)!=int or not 1<=span<=3600:raise ValueError('布局参数无效')
        if not self.add(items,True):return
        self.mode.setCurrentIndex(style);self.span.setValue(span)
    def load(self):
        p=QFileDialog.getOpenFileName(self,'追加监控方案','','JSON (*.json)')[0]
        if not p:return
        try:self.restore_file(p)
        except Exception as e:QMessageBox.warning(self,'方案导入失败',str(e))
    def save(self):
        p=QFileDialog.getSaveFileName(self,'新建方案 · 不含 DBC 路径','','JSON (*.json)')[0]
        if not p:return
        try:self.dump(p)
        except Exception as e:QMessageBox.warning(self,'导出失败',str(e))
    def export(self):
        p=QFileDialog.getSaveFileName(self,'新建数据文件','','CSV (*.csv)')[0]
        if not p:return
        try:
            with open(p,'x',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f);w.writerow(['通道','帧','方向','信号','时间','物理值','单位'])
                for t in self.cap.items.values():
                    b=t.b
                    t=self.frozen.get(b.key,t)
                    for stamp,v in (t.points if self.kind==2 else [(t.stamp,t.value[2])] if t.value else []):
                        if self.kind==2 and self.chart.zoom and not self.chart.start<=stamp<=self.chart.end:continue
                        w.writerow([b.src,b.label,b.direction,b.name,stamp,text(v),b.unit])
        except Exception as e:QMessageBox.warning(self,'导出失败',str(e))
