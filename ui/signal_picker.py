from PySide6.QtCore import Qt,QTimer,QMimeData,QPoint,QEvent
from PySide6.QtGui import QDrag,QShortcut,QKeySequence,QColor,QAction
from PySide6.QtWidgets import (QDialog,QWidget,QPushButton,QVBoxLayout,QHBoxLayout,QLabel,QTreeWidget,QTreeWidgetItem,QComboBox,QLineEdit,QSplitter,QHeaderView,QAbstractItemView,QFileDialog,QMessageBox,QMenu,QSpinBox,QInputDialog,QToolButton,QColorDialog,QSizePolicy,QApplication,QScrollArea)
from core.bindings import *
from base9 import button,combo,row
from dataclasses import replace
from ui.wide import show_value
from core.precision import text,raw_display


def tree(headers):
    t=QTreeWidget();t.setHeaderLabels(headers);t.setRootIsDecorated(False);t.setAlternatingRowColors(True);t.setSelectionMode(QAbstractItemView.ExtendedSelection);t.setUniformRowHeights(True);t.header().setSectionsMovable(True);t.header().setStretchLastSection(True);return t


def matches(q,k,m,s=None):
    if not q:return True
    if re.fullmatch(r'(0x)?[0-9a-f]+',q) and (q.startswith('0x') or any(c.isdigit() for c in q)):return int(q,16)==k[0]
    return q in ' '.join((m['name'],m.get('transmitter',''),s['name'] if s else '',(s.get('comment') or '') if s else '')).casefold()


class Picker(QDialog):
    def __init__(self,target,source='',preset=None,rx=True,db=None,path='',all_frame=False):
        super().__init__(target);self.target=target;self.host=target.host;self.setWindowTitle('添加信号 · '+target.parentWidget().windowTitle());self.resize(1040,690);self.basket={};self.offered=(db,path) if db else None;self.database={};self.path='';self.current=None;self.loading=False
        l=QVBoxLayout(self);self.src=combo(sorted(set(available_sources(self.host))|({source} if source else set())));self.src.setEditable(True);self.src.setInsertPolicy(QComboBox.NoInsert);self.src.setMinimumWidth(150);self.src.setToolTip('可直接输入未启动的通道，例如 PCAN_PCIBUS1 或 回放 CH2');self.src.setCurrentText(source or target.preferred());self.direction=combo(['Rx','Tx']);self.direction.setCurrentIndex(int(not rx));self.lib=combo(['通道库 / 跟随主库','主 DBC','内置样例']);self.lib.setMinimumWidth(148);self.extra={}
        last=target.previous if not source and not db and preset is None else {}
        if last:
            self.src.setCurrentText(last.get('src',target.preferred()));self.direction.setCurrentIndex(int(not last.get('rx',True)))
            if last.get('path'):
                path=last['path'];cache=file_db(self.host,path);self.extra[3]=(cache,path);self.lib.addItem(Path(path).name+('' if cache else ' · 文件失效'));self.lib.setCurrentIndex(3)
            else:self.lib.setCurrentIndex(last.get('lib',0))
        elif db:
            self.lib.addItem('来源视图 DBC');self.extra[3]=(db,path);self.lib.setCurrentIndex(3)
        elif self.src.currentText() in ('CAN1','CAN2','CAN3','CAN4') and getattr(self.host.engine,'db',None) and not source and not self.host.bus.online:self.src.setCurrentText('回放 CH1');self.lib.setCurrentIndex(1)
        row(l,'通道',self.src,'方向',self.direction,'数据库',self.lib,button('浏览 DBC…',self.browse),None)
        self.find=QLineEdit();self.find.setPlaceholderText('搜索 HEX 帧 ID、报文名称、信号名称、中文注释或发送节点');self.find.setClearButtonEnabled(True);l.addWidget(self.find)
        self.split=QSplitter(Qt.Vertical);l.addWidget(self.split,1);top=QSplitter();self.split.addWidget(top);self.frames=tree(['节点 / 报文','ID','B']);self.frames.setRootIsDecorated(True);self.frames.setColumnWidth(0,173);self.frames.setColumnWidth(1,104);self.frames.setSelectionMode(QAbstractItemView.SingleSelection);top.addWidget(self.frames)
        right=QWidget();v=QVBoxLayout(right);v.setContentsMargins(0,0,0,0);self.signals=tree(['信号名称','起始','位长','单位','注释']);v.addWidget(self.signals);self.signals.setColumnWidth(0,235)
        for i in (1,2,3):self.signals.setColumnWidth(i,58)
        row(v,button('全选',lambda:self.toggle(1)),button('反选',lambda:self.toggle(-1)),button('取消本页',lambda:self.toggle(0)),button('添加选中行 ↓',self.take_selected),None);top.addWidget(right);top.setSizes([340,660])
        lower=QWidget();v=QVBoxLayout(lower);v.setContentsMargins(0,0,0,0);self.label=QLabel();row(v,self.label,None,button('移除所选',self.remove),button('清空待选',self.empty));self.chosen=tree(['通道','方向','帧 ID','报文名称','信号名称','单位']);v.addWidget(self.chosen);self.chosen.setColumnWidth(1,62);self.chosen.setColumnWidth(3,210);self.chosen.setColumnWidth(4,240);self.split.addWidget(lower);self.split.setSizes([360,180]);self.hint=QLabel();self.hint.setWordWrap(False);self.hint.setTextFormat(Qt.PlainText);self.hint.setMinimumWidth(180);self.hint.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);self.ok=button('确定',self.accept);self.ok.setDefault(True);row(l,self.hint,button('取消',self.reject),button('应用',self.apply),self.ok)
        self.frames.currentItemChanged.connect(self.frame_changed);self.signals.itemChanged.connect(self.checked);self.signals.itemDoubleClicked.connect(self.double);self.chosen.itemDoubleClicked.connect(lambda *_:self.remove());self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.refresh);self.find.textChanged.connect(lambda *_:self.delay.start(120));self.lib.currentIndexChanged.connect(self.load);self.src.currentTextChanged.connect(self.load);self.direction.currentIndexChanged.connect(self.refresh);self.load();self.rebuild()
        if last.get('key') and tuple(last['key']) in self.nodes:
            it=self.nodes[tuple(last['key'])];self.frames.setCurrentItem(it);self.frames.scrollToItem(it)
        if all_frame and preset is None:
            self.setWindowTitle('按报文添加 · 双击左侧报文勾选这一帧所有信号');self.frames.itemDoubleClicked.connect(lambda item,_:self.toggle(1) if hasattr(item,'frame_key') else None)
        if preset is not None:
            if preset in self.nodes:self.frames.setCurrentItem(self.nodes[preset]);self.frames.scrollToItem(self.nodes[preset])
            else:self.hint.setText('此报文未匹配，请选择对应 DBC')
            if all_frame and self.current==preset:self.toggle(1)
        for i in range(self.src.count()):
            profile=self.host.ch.profiles.get(self.src.itemText(i))
            if profile and profile.alias:self.src.setItemData(i,profile.alias,Qt.ToolTipRole)
        self.src.setToolTip('CAN1–4 为模拟源；回放 CH 为文件；硬件请输入或选择 PCAN_ 通道。')
        self.find.setFocus()
    def browse(self):
        path=QFileDialog.getOpenFileName(self,'仅绑定本次所选信号','','DBC (*.dbc)')[0]
        if not path:return
        try:db=parse_dbc(path)[0]
        except Exception as e:return QMessageBox.warning(self,'无法加载 DBC',str(e))
        self.host.signal_files=getattr(self.host,'signal_files',{});self.host.signal_files[path]=db;idx=self.lib.count();self.extra[idx]=(db,path);self.lib.addItem(Path(path).name);self.lib.setCurrentIndex(idx)
    def load(self,*_):
        i=self.lib.currentIndex();self.path='';src=self.src.currentText().strip();w=self.host
        if i==0:self.database=source_db(w,src)
        elif i==1:
            self.database=w.engine.db
            if fingerprint(source_db(w,src))!=fingerprint(self.database):self.path=getattr(w.engine,'db_path','')
        elif i==2:self.database=w.bus.db;self.path=str(w.engine.root/'样例/工程验证.dbc')
        else:self.database,self.path=self.extra[i]
        self.refresh()
    def refresh(self,*_):
        self.delay.stop();old=self.current;self.frames.clear();self.nodes={};self.signals.clear();self.current=None;nodes={};q=self.find.text().strip().casefold();count=0
        for k,m in sorted(self.database.items()):
            found=[s for s in m['signals'] if matches(q,k,m,s)]
            if not found:continue
            name=m.get('transmitter') or '其他'
            if name not in nodes:nodes[name]=QTreeWidgetItem(self.frames,[name])
            it=QTreeWidgetItem(nodes[name],[m['name'],f'0x{k[0]:X} '+('EXT' if k[1] else 'STD'),str(m['dlc'])]);it.frame_key=k;it.fields=found;self.nodes[k]=it;count+=len(found)
        self.frames.expandAll();src=self.src.currentText().strip();hint='模拟' if src in ('CAN1','CAN2','CAN3','CAN4') else '离线回放' if src.startswith('回放 CH') else self.host.ch.profiles[src].alias if src in self.host.ch.profiles else '监听来源'
        self.hint.setText(f'{hint} · {len(self.nodes)} 帧 · {count} 个信号 · 勾选即加入待选区' if self.database else '没有可用数据库，请点击「浏览 DBC」');
        if self.nodes:self.frames.setCurrentItem(self.nodes.get(old) or next(iter(self.nodes.values())))
    def frame_changed(self,it,*_):
        self.signals.clear();self.current=getattr(it,'frame_key',None)
        if not self.current:return
        self.loading=True
        for s in it.fields:
            b=bind(self.src.currentText().strip(),self.current,self.direction.currentIndex()==0,self.database,s,self.path)
            a=QTreeWidgetItem(self.signals,[b.name,str(s['start_bit']),str(s['length']),b.unit,s.get('comment') or '']);a.binding=b;a.setCheckState(0,Qt.Checked if b.key in self.basket or b.key in self.target.cap.items else Qt.Unchecked)
            if b.key in self.target.cap.items:a.setDisabled(True);a.setToolTip(0,'已在目标视图')
        self.loading=False
    def checked(self,a,*_):
        if self.loading or not hasattr(a,'binding'):return
        b=a.binding
        if a.checkState(0)==Qt.Checked:self.basket[b.key]=b
        else:self.basket.pop(b.key,None)
        self.rebuild()
    def double(self,it,*_):
        if not it.isDisabled():it.setCheckState(0,Qt.Checked)
    def take_selected(self):self.toggle(1,self.signals.selectedItems())
    def toggle(self,mode,rows=None):
        self.loading=True
        for a in rows if rows is not None else [self.signals.topLevelItem(i) for i in range(self.signals.topLevelItemCount())]:
            if a.isDisabled():continue
            on=mode==1 or (mode<0 and a.checkState(0)!=Qt.Checked);a.setCheckState(0,Qt.Checked if on else Qt.Unchecked)
            if on:self.basket[a.binding.key]=a.binding
            else:self.basket.pop(a.binding.key,None)
        self.loading=False;self.rebuild()
    def rebuild(self):
        self.chosen.clear();self.label.setText(f'待添加 {len(self.basket)} 项 · 当前视图已有 {len(self.target.cap.items)} 项')
        for k,b in self.basket.items():a=QTreeWidgetItem(self.chosen,[b.src,b.direction,b.label,b.message,b.name,b.unit]);a.ref=k
    def remove(self):
        for it in self.chosen.selectedItems():self.basket.pop(it.ref,None)
        self.rebuild();self.frame_changed(self.frames.currentItem())
    def empty(self):self.basket.clear();self.rebuild();self.frame_changed(self.frames.currentItem())
    def apply(self):
        if not all(b.src for b in self.basket.values()):self.hint.setText('通道不能为空，请移除无效行后重选');return False
        if not self.target.add(list(self.basket.values())) and self.basket:return False
        self.target.previous=dict(src=self.src.currentText().strip(),rx=not bool(self.direction.currentIndex()),path=self.path,lib=self.lib.currentIndex() if self.lib.currentIndex()<3 else 0,key=list(self.current) if self.current else None)
        self.target.remember();self.empty();return True
    def accept(self):
        if self.apply():super().accept()


def destination(w,kind,key=None):
    dock=w.views.get(key) if key else w.new(kind)
    if dock and dock.widget().kind==kind:dock.show();dock.raise_();return dock.widget()


def targets(menu,w,action,skip=None):
    for kind,title in [(3,'添加到信号监控'),(2,'添加到曲线视图')]:
        sub=menu.addMenu(title)
        def send(k=kind,ident=None):
            dest=destination(w,k,ident)
            if dest:action(dest)
        for name,d in list(w.views.items()):
            if d.widget() is not skip and d.widget().kind==kind:sub.addAction(d.windowTitle(),lambda _=False,i=name,fn=send:fn(ident=i))
        sub.addSeparator();sub.addAction('＋ 新建视图',lambda _=False,fn=send:fn())


MIME='application/x-buslens-local-signals'

def drag_items(widget,items):
    if not items:return
    drag=QDrag(widget);drag.entries=items;widget._drag_entries=items;data=QMimeData();data.setData(MIME,b'1');drag.setMimeData(data)
    try:drag.exec(Qt.CopyAction)
    finally:widget._drag_entries=[]


class SignalTree(QTreeWidget):
    def __init__(self):
        super().__init__();self.setSelectionMode(QAbstractItemView.ExtendedSelection);self.setDragEnabled(True);self.setDragDropMode(QAbstractItemView.DragOnly)
    def startDrag(self,actions):drag_items(self,[replace(a.binding) for a in self.selectedItems() if hasattr(a,'binding')])
