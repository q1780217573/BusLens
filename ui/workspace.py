"""Shared log + decoder workspace and file/clipboard routing."""
from pathlib import Path
from PySide6.QtCore import Qt,QObject,QEvent,QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication,QMenu,QSplitter,QWidget,QLabel,QPushButton,QHBoxLayout,QLineEdit

class Workspace(QObject):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.row=-1;self.log_mode=False;self.rendering=False
        self.parse=w.pages.widget(0);self.log=w.pages.widget(2)
        w.pages.blockSignals(True);w.pages.removeTab(2);w.pages.insertTab(2,QWidget(),'');w.pages.removeTab(0)
        split=self.split=QSplitter(Qt.Vertical);split.setChildrenCollapsible(False);split.setHandleWidth(6)
        split.addWidget(self.log);split.addWidget(self.parse);self.parse.show();self.log.show();split.setSizes([310,450]);w.pages.insertTab(0,split,'日志与解析');w.pages.setCurrentIndex(0)
        w.pages.setTabVisible(2,False);w.pages.blockSignals(False);self.log.setMinimumHeight(132);self.parse.setMinimumHeight(220)
        self.log.layout().itemAt(0).widget().layout().addWidget(self.action('收起日志',self.collapse))
        self.log.layout().itemAt(1).widget().layout().addWidget(self.action('回到选中帧',self.restore))
        self.caption=QLabel('拖入 DBC / TRC / BLF / ASC · 单击或 ↑↓ 切换帧');self.caption.setTextFormat(Qt.PlainText);self.caption.setObjectName('heading');self.caption.setMinimumWidth(40)
        self.log.layout().insertWidget(2,self.caption);self.log.layout().setStretch(3,1);self.caption.setMinimumWidth(0)
        self.parse.layout().setStretch(3,1);self.parse.layout().itemAt(0).widget().layout().addWidget(self.action('日志',self.reveal))
        self.caption.setWordWrap(True);w.loggrid.setWordWrap(False);w.table.setWordWrap(False)
        self.log.layout().itemAt(0).widget().layout().addWidget(self.action('清空日志',self.clear_log))
        w.table.selectionModel().currentRowChanged.connect(self.selected)
        w.loggrid.doubleClicked.connect(self.preview);w.loggrid.clicked.connect(self.reselect)
        for j,width in enumerate([205,80,92,58,58,310]):w.loggrid.setColumnWidth(j,width)
        self.name_grids=(w.table,w.channels.preview);self.copy_widgets=(*self.name_grids,w.tree,w.loggrid,w.mon,w.stream,w.channels.agg,w.channels.trace,w.history)
        for v in self.copy_widgets:
            v.setContextMenuPolicy(Qt.CustomContextMenu);v.customContextMenuRequested.connect(lambda pt,view=v:self.context(view,pt))
        self.write=QApplication.clipboard().setText
        QApplication.instance().installEventFilter(self)
        w.bottom.hide();w.pages.currentChanged.connect(self.page_change)
    def selected(self,ix,*_):
        if ix.isValid() and ix.row()!=self.w.sel:self.w.focus_signal(ix.row())
    def clear_log(self):
        w=self.w
        if w.job and w.job.isRunning():return self.notice('请等待后台任务结束')
        w.frames=[];w.source=None;w.more=False;w.page=0;w.loggrid.store.replace([]);w.filter_log.clear();w.info.setText('未加载日志');w.info.setToolTip('');w.events=[];w.clear();self.row=-1
        self.caption.setText('拖入 DBC / TRC / BLF / ASC · 单击或 ↑↓ 切换帧')
    def action(self,text,fn):
        b=QPushButton(text);b.clicked.connect(fn);return b
    def page_change(self,i):
        if i==0 and not self.log.isHidden():self.w.bottom.hide()
    def reveal(self):
        self.w.pages.setCurrentIndex(0);self.log.show();self.w.bottom.hide();self.w.left.show();self.w.right.show()
    def collapse(self):self.log.hide();self.w.bottom.show()
    def notice(self,text):self.w.statusBar().showMessage(text,6000)
    def options(self,v):
        ix=v.currentIndex();w=self.w
        if not ix.isValid():return {}
        if v is w.tree:
            item=v.currentItem();k,name=item.data(0,Qt.UserRole);k=tuple(k)
            return {'复制信号名' if name else '复制报文名':name or w.db[k]['name'],'复制报文 ID':f'0x{k[0]:X}'}
        if ix.row()>=len(v.store.rows):return {}
        row=v.store.rows[ix.row()];choices={}
        if v in self.name_grids:choices.update({'复制信号名':str(row[0]),'复制物理值':str(row[2]),'复制原始值':str(row[1])})
        choices['复制整行']='\t'.join(map(str,row));choices['复制当前单元格']=str(row[ix.column()])
        if v is w.loggrid:choices.update({'复制报文 ID':str(row[1]),'复制 DATA':str(row[-1])})
        return choices
    def copy(self,text):self.write(text);self.notice('已复制：'+text[:80])
    def context(self,v,pt):
        ix=v.indexAt(pt)
        if not ix.isValid():return
        v.setCurrentIndex(ix);choices=self.options(v);menu=QMenu(v)
        if hasattr(self.w,'desktop_host') and v in (self.w.table,self.w.loggrid):
            from ui.signal_picker import targets,bind
            w=self.w;host=w.desktop_host;f=None
            if v is w.loggrid and ix.row()<len(w.frames):f=w.frames[ix.row()]
            elif self.log_mode and 0<=self.row<len(w.frames):f=w.frames[self.row]
            src=('回放 CH'+str(f.channel+1)) if f else '手动解析';key=(f.aid,f.ext) if f else w.current;rx=f.rx if f else True
            if v is w.table and key in w.db and ix.row()<len(w.rows):
                b=bind(src,key,rx,w.db,w.rows[ix.row()][0],getattr(w,'db_path',''))
                def send_snapshot(dest):
                    from core.logs import Frame
                    import time
                    if b.key in dest.cap.items:return
                    if not dest.add([b]):return
                    try:frame=f if f else Frame(time.time(),key[0],bytes(w.data),key[1],len(w.data)>8)
                    except ValueError:return
                    dest.cap.batch(src,[frame],w.db);dest.render(True)
                targets(menu,host,send_snapshot)
            else:targets(menu,host,lambda dest:dest.choose(source=src,preset=key,rx=rx,db=w.db,path=getattr(w,'db_path','')))
            menu.addSeparator()
        for title in choices:menu.addAction(title)
        act=menu.exec(v.viewport().mapToGlobal(pt))
        if act and act.text() in choices:self.copy(choices[act.text()])
    def eventFilter(self,obj,e):
        kind=e.type()
        if kind==QEvent.KeyPress and obj in self.copy_widgets and e.matches(QKeySequence.Copy):
            opts=self.options(obj)
            if opts:self.copy(next(iter(opts.values())));return True
        if kind not in (QEvent.DragEnter,QEvent.DragMove,QEvent.Drop):return False
        if not isinstance(obj,QWidget) or not (obj is self.w or self.w.isAncestorOf(obj)):return False
        if not e.mimeData().hasUrls():return False
        paths=[Path(url.toLocalFile()) for url in e.mimeData().urls() if url.isLocalFile()]
        if not paths or not all(p.suffix.lower() in ('.dbc','.trc','.blf','.asc') for p in paths):
            e.ignore();self.notice('请拖入 DBC / TRC / ASC / BLF 文件');return True
        e.setDropAction(Qt.CopyAction);e.accept()
        if kind==QEvent.Drop:QTimer.singleShot(0,lambda:self.open_paths(paths))
        return True
    def open_paths(self,paths):
        w=self.w;dbc=[p for p in paths if p.suffix.lower()=='.dbc'];logs=[p for p in paths if p not in dbc]
        if len(dbc)>1 or len(logs)>1 or not all(p.is_file() for p in paths):return self.notice('每次可同时拖入一个 DBC 和一个日志文件')
        if w.job and w.job.isRunning():return self.notice('后台任务进行中，请稍后重试')
        composing=w.sender.isVisible()
        if dbc and not w.load(dbc[0]):return
        if composing and not logs:w.tools.open('dbc');return
        self.reveal()
        if logs:self.notice(f"正在打开 {logs[0].name}");w.run_job(logs[0])
        elif dbc:self.notice(f'已加载 {dbc[0].name}，{len(w.db)} 条报文')
    def reselect(self,ix):
        if not self.log_mode or self.row!=ix.row():self.preview(ix)
    def restore(self):
        if self.w.loggrid.currentIndex().isValid():self.preview(self.w.loggrid.currentIndex())
    def preview(self,ix,*_):
        w=self.w
        if not ix.isValid() or ix.row()>=len(w.frames):return
        self.row=ix.row();a=w.frames[self.row];key=(a.aid,a.ext);msg=w.db.get(key);self.log_mode=True
        title=f'{Path(w.source).name}  /  第 {w.page+1} 页 · 行 {self.row+1}   0x{a.aid:X}  {"EXT" if a.ext else "STD"}    {len(a.data)} B'
        self.caption.setToolTip(title)
        if not msg or a.remote or len(a.data)!=msg['dlc']:
            reason='未匹配 DBC' if not msg else '远程帧' if a.remote else f"定义 {msg['dlc']} B，长度不符"
            w.clear();self.log_mode=True;w.ident.setText(hex(a.aid));w.kind.setCurrentIndex(int(a.ext));w.payload.setText(a.data.hex(' ').upper());w.head.setText(reason);w.quick.setText(reason);self.caption.setText(title+'   ·   '+reason);return
        self.caption.setText(title);self.rendering=True
        try:w.snapshot(key,a.data)
        finally:self.rendering=False
        w.quick.setText('\n'.join(f"{s['name']}  {x} {s['unit']}" for s,_,x in w.rows) or '该报文无信号定义')
    def pick(self,item,col):
        w=self.w;key,name=item.data(0,Qt.UserRole);key=tuple(key);w.pages.setCurrentIndex(0);w.tree.setFocus()
        if (self.log_mode or w.frames) and w.current!=key:
            self.notice(f'浏览 0x{key[0]:X} {name} · 保留当前帧，Ctrl+C 复制名称；手动输入请直接编辑 ID');return
        if w.current!=key:
            w.clear();w.ident.setText(hex(key[0]));w.kind.setCurrentIndex(int(key[1]))
        if name:
            for i,(s,_,_) in enumerate(w.rows):
                if name==s['name']:
                    if w.table.isRowHidden(i):w.signal_query.clear()
                    w.focus_signal(i);w.table.scrollTo(w.table.store.index(i,0));break
            else:self.notice('该信号不属于当前有效分支；Ctrl+C 可复制名称')
    def manual(self,item):
        w=self.w;key,name=item.data(0,Qt.UserRole)
        if name or w.frames:return
        self.log_mode=False;w.clear();w.ident.setText(hex(key[0]));w.kind.setCurrentIndex(int(key[1]));w.head.setText('手动输入 · 可回到选中帧');w.pages.setCurrentIndex(0)


