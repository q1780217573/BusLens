from .floating import Dock,tool_pin
from core.precision import raw_display,text,details
from .wide import show_value
from PySide6.QtCore import Qt,QTimer,QSettings,QByteArray
from PySide6.QtGui import QIcon,QShortcut,QKeySequence,QColor
from PySide6.QtWidgets import (QScrollArea,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QDockWidget,QTreeWidget,QTreeWidgetItem,QLineEdit,QPushButton,QComboBox,QLabel,QTabWidget,QFileDialog,QCheckBox,QTableWidget,QTableWidgetItem,QApplication,QHeaderView,QAbstractItemView,QMessageBox)
from pathlib import Path
from core.dbc import parse_dbc
from core.codec import decode_message,parse_input
from core.logs import Frame
from core.monitor import Monitor
import sys
from .lab import Lab
from . import shell
from .widgets import Grid,Job,Trace


def panel(*widgets,vertical=True):
    box=QWidget();lay=(QVBoxLayout if vertical else QHBoxLayout)(box);lay.setContentsMargins(5,4,5,4)
    for w in widgets:lay.addWidget(w)
    return box

def bar(*widgets):return panel(*widgets,vertical=False)

def button(label,fn):
    b=QPushButton(label);b.clicked.connect(lambda checked=False:fn());return b

def combo(*names):
    w=QComboBox();w.addItems(names);return w

class Window(QMainWindow):
    def __init__(self,root):
        super().__init__();self.root=root;self.resize(1440,900);self.setWindowTitle('BusLens · 观澜 4.0.0 | 离线分析及通道详情')
        self.setWindowIcon(QIcon(str(root/'app.ico')));self.setAcceptDrops(True)
        self.cfg=QSettings(str(root/'分析工作区V4.0.0.ini'),QSettings.IniFormat)
        self.job=None;self.frames=[];self.hist=[];self.db={};self.base={};self.rows=[];self.current=None;self.sel=0
        self.pages=QTabWidget();self.setCentralWidget(self.pages);self.setDockNestingEnabled(True)
        self.find=QLineEdit();self.find.setPlaceholderText('搜索 ID / 报文 / 信号');self.tree=QTreeWidget();self.tree.setHeaderLabels(['DBC 资源管理器']);self.tree.itemClicked.connect(self.pick);self.tree.itemDoubleClicked.connect(lambda item,col:self.workspace.manual(item))
        self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.rebuild);self.find.textChanged.connect(lambda:self.delay.start(180))
        self.left=self.dock('报文与信号',panel(self.find,bar(button('展开',self.tree.expandAll),button('折叠',self.tree.collapseAll)),self.tree),Qt.LeftDockWidgetArea)
        self.ident=QLineEdit('0x214');self.ident.setMaximumWidth(114);self.payload=QLineEdit();self.payload.returnPressed.connect(self.decode);self.ident.returnPressed.connect(self.decode)
        self.kind=combo('标准帧','扩展帧');self.radix=combo('自动 / DEC','HEX');self.table=Grid('信号名称 Raw 物理值 单位 枚举 起始位 位长 注释');self.table.clicked.connect(lambda ix:self.focus_signal(ix.row()));self.table.doubleClicked.connect(lambda ix:show_value(self,*self.rows[ix.row()]))
        self.head=QLabel('未解析');self.head.setTextFormat(Qt.PlainText);self.head.setMinimumWidth(170);self.head.setWordWrap(True)
        self.byteview=QTableWidget(1,0);self.byteview.setEditTriggers(QAbstractItemView.NoEditTriggers);self.byteview.verticalHeader().hide();self.byteview.setFixedHeight(84);self.byteview.horizontalHeader().setDefaultSectionSize(49);self.byteview.cellClicked.connect(self.pick_byte)
        self.pages.addTab(panel(bar(self.ident,self.radix,self.kind,self.payload,button('解析',self.decode),button('粘贴',self.paste),button('清空',self.clear)),bar(self.head,button('设为基准',self.pin),button('复制信号名',self.copy_name)),self.byteview,self.table),'DBC 解析')
        self.props=QLabel();self.props.setMargin(13);self.props.setTextFormat(Qt.RichText);self.props.setAlignment(Qt.AlignTop);self.props.setWordWrap(True);self.diff=QLabel();self.diff.setTextFormat(Qt.PlainText);self.diff.setWordWrap(True);self.trace=Trace();right=QTabWidget()
        for w,n in [(self.props,'属性'),(self.trace,'曲线'),(self.diff,'对比')]:right.addTab(w,n)
        self.right=self.dock('信号检查器',right,Qt.RightDockWidgetArea)
        self.bits=QTableWidget(0,9);self.bits.setHorizontalHeaderLabels('7 6 5 4 3 2 1 0 HEX'.split());self.bits.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.bits.setEditTriggers(QAbstractItemView.NoEditTriggers);self.bits.cellClicked.connect(self.bit)
        self.edit=QCheckBox('编辑 Bit（仅内存）');self.history=Grid('报文 类型 数据');self.history.doubleClicked.connect(lambda ix:self.snapshot(*self.hist[ix.row()]))
        bottom=QTabWidget();bottom.addTab(panel(bar(self.edit,button('浮动 / 停靠',lambda:self.bottom.setFloating(not self.bottom.isFloating())),button('收起',lambda:self.bottom.hide())),self.bits),'Bit 矩阵');bottom.addTab(self.history,'解析历史')
        self.bits.verticalHeader().setMinimumSectionSize(18);self.bits.verticalHeader().setDefaultSectionSize(22)
        for b in bottom.findChildren(QPushButton):b.setMaximumWidth(112)
        self.setCorner(Qt.BottomLeftCorner,Qt.LeftDockWidgetArea);self.setCorner(Qt.BottomRightCorner,Qt.RightDockWidgetArea)
        self.bottom=self.dock('辅助工作区',bottom,Qt.BottomDockWidgetArea)
        from .composer import Composer
        self.sender=Composer(self);self.pages.addTab(QWidget(),'')
        self.monitor=Monitor();self.paused=QCheckBox('暂停显示');self.mon=Grid('ID 方向 计数 变化 周期ms 数据');self.stream=Grid('时间 ID 方向 帧型 通道 数据');self.stream.doubleClicked.connect(lambda ix:self.load_frame(self.visible_frames[ix.row()]));self.visible_frames=[]
        self.loggrid=Grid('时间秒 ID 类型 方向 长度 数据')
        self.info=QLabel('单击解析 · ↑↓ 切帧');self.source=None;self.page=0;self.more=False;self.filter_log=QLineEdit();self.filter_log.setPlaceholderText('十六进制 ID（如 200） / Rx / Tx / FD / EXT');self.filter_log.returnPressed.connect(lambda:self.jump(0));self.pages.addTab(panel(bar(button('打开日志',self.log_open),button('转换并校验',self.convert),self.info),bar(self.filter_log,button('筛选',lambda:self.jump(0)),button('上一页',lambda:self.jump(self.page-1)),button('下一页',lambda:self.jump(self.page+1))),self.loggrid),'日志分析与转换')
        self.lab=Lab(self);self.pages.addTab(QWidget(),'');self.pages.addTab(self.lab.graph,'信号曲线')
        self.lab.graphs.addWidget(button('清空曲线',self.lab.clear_plots))
        self.tree.itemExpanded.connect(self.expand_item)
        self.loggrid.selectionModel().currentRowChanged.connect(self.preview)
        self.quick=QLabel();self.quick.setTextFormat(Qt.PlainText);self.quick.setWordWrap(True);right.addTab(self.quick,'日志预览');self.inspector=right
        self.signal_query=QLineEdit();self.signal_query.setPlaceholderText('筛选信号');self.signal_query.textChanged.connect(self.filter_signals)
        self.pages.widget(0).layout().itemAt(1).widget().layout().addWidget(self.signal_query)
        self.pages.widget(0).layout().itemAt(1).widget().layout().addWidget(button('加入曲线',self.lab.watch))
        self.table.setColumnWidth(0,140)
        for col,width in enumerate([140,72,80,58,64,60,50,115]):self.table.setColumnWidth(col,width)
        self.resizeDocks([self.left,self.right],[224,236],Qt.Horizontal);self.resizeDocks([self.bottom],[256],Qt.Vertical)
        self.statusBar().showMessage('BusLens  4.0.0    |    仅离线 · 未连接硬件    |    Ctrl+F 搜索    Ctrl+J 矩阵')
        tb=self.addToolBar('工作区');tb.setObjectName('toolbar');tb.setMovable(False)
        brand=QLabel('  BusLens   ');brand.setStyleSheet('font: bold 18px Segoe UI; color:#3983eb;');tb.addWidget(brand);tb.addSeparator()
        for name,fn in [('打开 DBC',self.browse),('示例',self.example),('标准布局',self.standard),('专注解析',self.focus_layout)]:tb.addWidget(button(name,fn))
        for dock in (self.left,self.right,self.bottom):tb.addAction(dock.toggleViewAction())
        self.fontsize=combo('标准 15','大字 17','紧凑 13');self.fontsize.setCurrentIndex(int(self.cfg.value('font',0)));self.fontsize.currentIndexChanged.connect(self.style_ui);tb.addWidget(self.fontsize)
        self.theme=combo('跟随系统','浅色','深色');tb.addWidget(self.theme);self.theme.currentIndexChanged.connect(self.style_ui);QApplication.styleHints().colorSchemeChanged.connect(self.style_ui)
        shell.install(self)
        from .workspace import Workspace
        self.workspace=Workspace(self)
        self.theme.setCurrentIndex(int(self.cfg.value('theme',0)));self.style_ui()
        self.shortcuts=[]
        for k,fn in [('Ctrl+O',self.browse),('Ctrl+F',self.search),('Ctrl+1',lambda:self.pages.setCurrentIndex(0)),('Ctrl+M',lambda:self.pages.setCurrentIndex(5)),('Ctrl+J',lambda:self.bottom.setVisible(not self.bottom.isVisible()))]:
            sh=QShortcut(QKeySequence(k),self);sh.activated.connect(fn);self.shortcuts.append(sh)
        from .tools_tx import Tools
        self.tools=Tools(self);self.pages.setTabVisible(1,False);self.pages.setTabVisible(3,False)
        self.sender.targets();self.initial=self.saveState();self.restoreState(self.cfg.value('layout',QByteArray()))
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(100);tool_pin(self)

    def dock(self,name,widget,area):
        d=Dock(name,self);d.setObjectName(name);d.setWidget(widget);self.addDockWidget(area,d);return d
    def showEvent(self,e):
        if hasattr(self,'_pending_theme'):
            self.theme.setCurrentIndex(self._pending_theme);del self._pending_theme
        super().showEvent(e)
    def standard(self):
        self.workspace.log.show()
        self.restoreState(self.initial)
        if hasattr(self,"desktop_host"):self.rail.hide();self.channelbar.hide()
        self.workspace.reveal()
    def focus_layout(self):self.pages.setCurrentIndex(0);self.workspace.collapse();self.bottom.hide();self.right.hide()
    def style_ui(self,*_):
        dark=self.theme.currentIndex()==2 or (not self.theme.currentIndex() and QApplication.styleHints().colorScheme()==Qt.ColorScheme.Dark)
        bg,fg,alt,border,sel=('#19212c','#e2eaf5','#1e2835','#39495d','#245497') if dark else ('#ffffff','#202d40','#f6f8fb','#d2dbe7','#d9e8ff')
        self.setStyleSheet(f'''QWidget{{background:{bg};color:{fg};font-family:"Microsoft YaHei UI";font-size:{[15,17,13][self.fontsize.currentIndex()]}px;}}
        QHeaderView::section,QDockWidget::title,QToolBar,QTabBar::tab{{background:{alt};padding:7px;border:0px;}}
        QTabBar::tab:selected{{border-bottom:2px solid #3983eb;color:{fg};font-weight:600;}}
        QToolBar{{spacing:6px;}} QHeaderView::section{{padding:4px;}} QToolButton:checked{{background:{sel};border-radius:4px;padding:5px;}}
        QLineEdit,QComboBox,QPushButton{{border:1px solid {border};border-radius:4px;padding:6px;}}
        QPushButton:hover,QTreeView::item:selected,QTableView::item:selected{{background:{sel};color:{fg};}}
        QTableView,QTreeView{{border:1px solid {border};alternate-background-color:{alt};}}
        QTreeView::item{{height:34px;}} QLineEdit{{font-family:Consolas;}}'''+shell.extra(self,dark))
        if hasattr(self,"_dpi_manager"):self._dpi_manager.schedule(self,True)
        self.loggrid.setColumnWidth(0,[183,218,162][self.fontsize.currentIndex()])
        if self.rows:self.focus_signal(self.sel)
    def search(self):self.pages.setCurrentIndex(0);self.left.show();self.find.setFocus();self.find.selectAll()
    def browse(self):
        h=getattr(self,'desktop_host',None)
        if h and getattr(h,'engine',None) is self and hasattr(h,'studio'):return h.studio.dbc()
        p=QFileDialog.getOpenFileName(self,'选择 DBC',str(self.root),'DBC (*.dbc)')[0]
        if p:self.load(p)
    def example(self):
        if self.load(self.root/'样例/工程验证.dbc'):self.snapshot((532,False),bytes.fromhex('E803DC0503018A2F'))
    def load(self,p):
        try:db=parse_dbc(p)[0]
        except ValueError as exc:
            try:db=parse_dbc(p,compatible=True)[0]
            except Exception as fallback:self.error(str(fallback));return False
            if not db.issues:self.error(str(exc));return False
            box=QMessageBox(self);box.setWindowTitle('DBC 严格校验失败');box.setIcon(QMessageBox.Warning)
            box.setText(f'{exc}\n\n兼容模式将隔离 {len(db.blocked)} 个报文 ID，仅载入其余 {len(db)} 条。\n隔离项不可按 DBC 解码或组帧。继续？')
            box.setDetailedText('\n'.join(db.issues));box.setStandardButtons(QMessageBox.Yes|QMessageBox.No);box.setDefaultButton(QMessageBox.No)
            if box.exec()!=QMessageBox.Yes:return False
        except Exception as exc:self.error(str(exc));return False
        composing=self.tools.windows["dbc"].isVisible()
        tools=self.tools.windows['dbc'].body
        if tools.active or self.sender.pending:return self.error('请先停止 DBC 发送任务')
        if tools.frames:
            if QMessageBox.question(self,'更换 DBC','更换 DBC 会清空原库发送列表，继续？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return False
            tools.clear()
        if hasattr(self,'desktop_host'):self.desktop_host.queue_save()
        self.lab.reset();self.quick.clear();self.db_path='' if db.issues else str(p);self.db=db;self.sender.database(p);tools.reload();self.clear();self.base.clear();self.hist.clear();self.history.store.replace([]);self.find.clear();self.rebuild();self.left.setWindowTitle(Path(p).name+(f' · 隔离 {len(db.blocked)} 项' if db.issues else ''));self.left.setToolTip('\n'.join(db.issues));self.workspace.restore();self.tools.open("dbc") if composing else None;self.statusBar().showMessage(f"已加载 {Path(p).name} · {len(db)} 条报文",4000);return True
    def rebuild(self):
        self.tree.clear();q=self.find.text().lower().strip()
        for k,msg in sorted(self.db.items()):
            n,ext=k;name=f"0x{n:X} {'EXT' if ext else 'STD'} {msg['name']}";hit=q in name.lower() or q==str(n)
            rows=[s['name'] for s in msg['signals'] if hit or q in s['name'].lower()]
            if not hit and not rows:continue
            parent=QTreeWidgetItem(self.tree,[name]);parent.setData(0,Qt.UserRole,(k,''))
            if q:
                for text in rows:QTreeWidgetItem(parent,[text]).setData(0,Qt.UserRole,(k,text))
                parent.setExpanded(True)
            elif rows:parent.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
    def expand_item(self,item):
        if item.parent() or item.childCount():return
        k=tuple(item.data(0,Qt.UserRole)[0])
        for s in self.db[k]['signals']:
            QTreeWidgetItem(item,[s['name']]).setData(0,Qt.UserRole,(k,s['name']))
    def filter_signals(self):
        q=self.signal_query.text().casefold()
        for i,(s,_,_) in enumerate(self.rows):self.table.setRowHidden(i,q not in s['name'].casefold())
    def preview(self,ix,*_):self.workspace.preview(ix)
    def pick(self,item,col):self.workspace.pick(item,col)
    def clear(self):
        self.workspace.log_mode=False
        self.rows=[];self.current=None;self.table.store.replace([]);self.byteview.setColumnCount(0);self.bits.setRowCount(0);self.payload.clear();self.quick.clear();self.props.clear();self.diff.clear();self.trace.samples=[];self.trace.update();self.head.setText('未解析')
    def paste(self):self.payload.setText(QApplication.clipboard().text().strip());self.decode()
    def decode(self):
        try:
            txt=self.ident.text().strip();radix=16 if self.radix.currentIndex() or txt.lower().startswith('0x') else 10
            key=(int(txt,radix),bool(self.kind.currentIndex()));n=self.db[key]['dlc']
            aid,data=parse_input(self.payload.text(),txt,n,radix);self.snapshot((aid,key[1]),data)
        except Exception as exc:self.error(str(exc))
    def snapshot(self,key,data):
        try:msg=self.db[key];rows=decode_message(data,msg)
        except Exception as exc:self.error(f'无法解析 {key}：{exc}');return
        if hasattr(self,'desktop_host') and not self.workspace.rendering:
            import time
            self.desktop_host.publish_manual(key,data,self.db,time.time())
        previous=self.rows[self.sel][0]['name'] if self.rows and self.current==key else None
        if self.current!=key:self.trace.samples=[]
        self.current=key;self.data=data;self.rows=rows;self.base.setdefault(key,data);self.pages.setCurrentIndex(0)
        self.ident.setText(hex(key[0]));self.kind.setCurrentIndex(int(key[1]));self.payload.setText(data.hex(' ').upper());self.head.setText(f"{msg['name']}  ·  {len(data)} B  ·  {len(rows)} 信号")
        self.table.store.replace([(s['name'],raw_display(s,v),text(x),s['unit'],s['enums'].get(v,''),s['start_bit'],s['length'],s['comment']) for s,v,x in rows])
        if not self.workspace.rendering:
            self.workspace.log_mode=False
            if self.frames:self.workspace.caption.setText('手动快照 · 日志位置已保留，点击「回到选中帧」恢复')
        if not self.hist or self.hist[0]!=(key,data):self.hist.insert(0,(key,data))
        self.hist=self.hist[:100];self.history.store.replace([(hex(k[0]),'EXT' if k[1] else 'STD',a.hex(' ')) for k,a in self.hist])
        self.sel=next((i for i,(s,_,_) in enumerate(rows) if s['name']==previous),0)
        self.filter_signals();self.inspector.setCurrentIndex(0) if self.inspector.currentWidget()==self.quick else None
        if rows:self.focus_signal(self.sel,True)
        else:self.props.clear();self.diff.clear();self.draw_bits(())
    def pin(self):
        if self.current:self.base[self.current]=self.data;self.focus_signal(self.sel)
    def copy_name(self):
        if self.rows:QApplication.clipboard().setText(self.rows[self.sel][0]['name'])
    def focus_signal(self,i,append=False):
        if not 0<=i<len(self.rows):return
        if i!=self.sel:self.trace.samples=[]
        self.sel=i;self.table.selectRow(i);s,v,x=self.rows[i];p=s['plan'];base=self.base[self.current]
        from html import escape
        color='#87b7ff' if self.dark else '#2468de'
        fields=[('原始值',str(v)),('起始位',s['start_bit']),('信号长度',str(s['length'])+' bit'),('字节序','Intel' if p.little else 'Motorola'),('缩放系数',s['factor']),('偏移量',s['offset']),('范围',f"{s['min']} ~ {s['max']}")]
        self.props.setText(f"<h3>{escape(s['name'])}</h3><span style='color:{color};font-size:24px;font-weight:600'>{text(x)}</span> {escape(s['unit'])}<p>{escape(s['comment'])}</p><hr><p><b>信号定义</b></p>"+"<table width='100%' cellspacing='6'>"+''.join(f"<tr><td>{k}</td><td align='right'>{z}</td></tr>" for k,z in fields)+f"</table><hr><p><b>解析公式</b></p>{v} × {s['factor']} + {s['offset']}")
        if s['length']>64:
            self.props.setText('<b>'+escape(s['name'])+'</b><pre>'+escape(details(s,v,x)).replace('Raw DEC: ','Raw DEC: <br>').replace('物理值: ','物理值: <br>')+'</pre>')
        prev={a['name']:z for a,_,z in decode_message(base,self.db[self.current])}
        self.diff.setText(f"基准值  {prev.get(s['name'],'非当前分支')}\n当前值  {x}\n变化位数  {sum((a^b).bit_count() for a,b in zip(base,self.data))}")
        if append or not self.trace.samples:self.trace.samples=(self.trace.samples+[x])[-200:]
        self.trace.update();self.draw_bits(p.bits)
    def pick_byte(self,row,i):
        for j,(s,_,_) in enumerate(self.rows):
            if any(b//8==i for b in s['plan'].bits):self.focus_signal(j);return
    def draw_bits(self,selected):
        self.byteview.setColumnCount(len(self.data));self.byteview.setHorizontalHeaderLabels([f'{i:02}' for i in range(len(self.data))]);self.byteview.clearSelection()
        for i,b in enumerate(self.data):
            cell=QTableWidgetItem(f'{b:02X}');cell.setTextAlignment(Qt.AlignCenter)
            if any(x//8==i for x in selected):cell.setBackground(QColor('#2867d8'));cell.setForeground(QColor('white'))
            self.byteview.setItem(0,i,cell)
        if selected:self.byteview.scrollToItem(self.byteview.item(0,selected[0]//8))
        self.bits.setRowCount(len(self.data));self.bits.setVerticalHeaderLabels([str(i) for i in range(len(self.data))])
        for i,b in enumerate(self.data):
            for c in range(9):
                k=i*8+7-c;item=QTableWidgetItem(f'{b:02X}' if c==8 else str(b>>(7-c)&1));item.setTextAlignment(Qt.AlignCenter)
                if c<8 and k in selected:item.setBackground(QColor('#2867d8'));item.setForeground(QColor('white'))
                elif c<8:
                    owner=next((j for j,(s,_,_) in enumerate(self.rows) if k in s['plan'].bits),None)
                    if owner is not None:
                        color=QColor(['#3983eb','#0fa78d','#9b71db','#dd922c','#df6e8e','#249fc3','#8da144'][owner%7]);color.setAlpha(48);item.setBackground(color)
                self.bits.setItem(i,c,item)
        if selected:self.bits.scrollToItem(self.bits.item(selected[0]//8,0))
    def bit(self,i,c):
        if c==8:return
        k=i*8+7-c
        if self.edit.isChecked():
            a=bytearray(self.data);a[i]^=1<<(7-c);self.snapshot(self.current,bytes(a))
        for j,(s,_,_) in enumerate(self.rows):
            if k in s['plan'].bits:self.focus_signal(j);break
    def tick(self):
        if self.paused.isChecked() or not self.monitor.poll():return
        self.visible_frames=list(self.monitor.recent)
        self.stream.store.replace([(f'{a.ts:.6f}',hex(a.aid),'Rx' if a.rx else 'Tx',('EXT' if a.ext else 'STD')+(' FD' if a.fd else ''),a.channel,a.data.hex(' ')) for a in self.visible_frames]);self.stream.scrollToBottom()
    def load_frame(self,a):self.snapshot((a.aid,a.ext),a.data)
    def log_open(self):
        p=QFileDialog.getOpenFileName(self,'打开日志',str(self.root),'CAN (*.asc *.trc *.blf)')[0]
        if p:self.run_job(p)
    def convert(self):
        p=QFileDialog.getOpenFileName(self,'选择源日志',str(self.root),'CAN (*.asc *.trc *.blf)')[0]
        if not p:return
        out=QFileDialog.getSaveFileName(self,'另存为新文件',str(Path(p).with_suffix('.converted.trc')),'CAN (*.trc *.asc *.blf)')[0]
        if out:self.run_job(p,out)
    def jump(self,n):
        if self.source and n>=0 and (n<=self.page or self.more):self.run_job(self.source,page=n)
    def run_job(self,p,out=None,page=None):
        if self.job and self.job.isRunning():return self.error('已有后台任务')
        self.workspace.reveal();self.info.setText('后台处理中…');
        if page is None and not out:self.filter_log.clear()
        self.job=Job(p,out,page or 0,self.filter_log.text());self.job.result.connect(self.loaded);self.job.error.connect(self.error);self.job.start()
    def loaded(self,result):
        if isinstance(result,int):self.info.setText(f'转换回读通过 {result} 帧');return
        self.frames,self.more,self.page,self.source,q=result;self.quick.clear();self.info.setText(f'第 {self.page+1} 页 · {len(self.frames)} 帧'+(' · 还有更多' if self.more else ' · 末页'))
        self.events=self.job.events
        if self.events:self.info.setText(self.info.text()+f' · ST {len(self.events)}')
        self.info.setToolTip('\n'.join(f'行 {i}: {v}' for i,v in self.events[:30]))
        self.workspace.row=-1
        self.loggrid.store.replace([(f'{a.ts:.6f}',hex(a.aid),('EXT' if a.ext else 'STD')+(' FD' if a.fd else ''),'Rx' if a.rx else 'Tx',a.dlc,a.data.hex(' ')) for a in self.frames])
        if self.frames:self.loggrid.selectRow(0)
        else:self.clear();self.workspace.caption.setText('当前筛选无匹配帧')
    def error(self,text):self.info.setText('请检查输入或任务状态');QMessageBox.warning(self,'BusLens',text)
    def closeEvent(self,e):
        if getattr(self,'keep_alive',False):self.hide();e.ignore();return
        if self.job and self.job.isRunning():self.job.requestInterruption();self.statusBar().showMessage('请等待当前任务结束后关闭');e.ignore();return
        if not self.tools.stop():e.ignore();return
        if not self.channels.stop_all():e.ignore();return
        QApplication.instance().removeEventFilter(self.workspace);self.lab.finish();self.cfg.setValue('font',self.fontsize.currentIndex());self.cfg.setValue('theme',self.theme.currentIndex());self.cfg.setValue('layout',self.saveState());self.cfg.sync();e.accept()

