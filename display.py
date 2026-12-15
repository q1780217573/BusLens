"""Qt handles device pixels; this module works in logical pixels only."""
import hashlib,json,math,re
from PySide6.QtCore import QObject,QTimer,QEvent,Qt,QSize,QPoint,QRect,QByteArray
from PySide6.QtGui import QFont,QFontMetrics,QIcon,QPixmap,QPainter,QKeySequence
from PySide6.QtWidgets import (QApplication,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,QComboBox,QCheckBox,QSpinBox,QDialogButtonBox,QMainWindow,QToolBar,QToolButton,QTableView,QTreeView,QHeaderView,QDockWidget,QScrollArea,QLayout,QSizePolicy,QMenu,QMessageBox,QFileDialog,QAbstractSpinBox,QLineEdit,QTabBar)
from PySide6.QtSvg import QSvgRenderer
from shiboken6 import isValid

LEVELS=[80,90,100,110,120,125,135,150,175,200]
DEFAULT={'zoom':100,'ui':13,'hex':13,'row':24,'density':1,'auto':True,'contrast':False}

def screen_id(s):
    def signature(x):return '|'.join((x.manufacturer(),x.model(),x.serialNumber(),x.name() if not x.serialNumber() else ''))
    key=signature(s)
    if not key.strip('|') or sum(signature(x)==key for x in QApplication.screens())!=1:return 'common'
    return hashlib.sha256(key.encode()).hexdigest()[:20]

def clean(p):
    out=DEFAULT.copy()
    for k,lo,hi in [('zoom',80,200),('ui',11,22),('hex',11,26),('row',18,42),('density',0,2)]:
        try:out[k]=max(lo,min(hi,int(p.get(k,DEFAULT[k]))))
        except (ValueError,TypeError):pass
    for k in ('auto','contrast'):out[k]=bool(p.get(k,DEFAULT[k]))
    return out

def svg_icon(path,color,side=32):
    xml=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}"><path d="{path}" fill="none" stroke="{color}" stroke-width="{2.5 if side==32 else 1.7}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    r=QSvgRenderer(QByteArray(xml.encode()));icon=QIcon()
    for n in (16,20,21,24,26,29,32,36,40,44,48,58,64,72,96,128,160):
        px=QPixmap(n,n);px.fill(Qt.transparent);p=QPainter(px);r.render(p);p.end();icon.addPixmap(px)
    return icon

def data_font(w):
    f=QFont('Consolas');f.setPixelSize(w.window().property('hexPx') or 13);return f

def step(w):return QFontMetrics(data_font(w)).horizontalAdvance('FF ')

def clamp(w,area):
    if w.isMaximized() or w.isFullScreen() or w.isMinimized():return
    frame=w.frameGeometry();mx=max(0,frame.width()-w.width());my=max(0,frame.height()-w.height());width=min(w.width(),max(240,area.width()-mx-8));height=min(w.height(),max(150,area.height()-my-8))
    if (width,height)!=(w.width(),w.height()):w.resize(width,height)
    frame=w.frameGeometry();x=max(area.left(),min(frame.left(),area.right()-frame.width()+1));y=max(area.top(),min(frame.top(),area.bottom()-frame.height()+1))
    if frame.topLeft()!=QPoint(x,y):w.move(QPoint(x,y))

def wrap_dialog(d):
    if getattr(d,'_dpi_scroll',None) or not d.layout():return
    box=QWidget();box.setLayout(d.layout());sc=QScrollArea();sc.setWidgetResizable(True);sc.setFrameShape(QScrollArea.NoFrame);sc.setWidget(box);sc.setMinimumSize(0,0);d.setMinimumSize(0,0);l=QVBoxLayout(d);l.setContentsMargins(0,0,0,0);l.addWidget(sc);d._dpi_scroll=sc

class Display(QObject):
    def __init__(self,host):
        super().__init__(host);self.host=host;self.ini=host.ini;self.app=QApplication.instance();self.separate=self.ini.value('display/perScreen',True,type=bool);self.preview=None;self.running=False;self.pending={};self._screens=set()
        from ui.popup_style import PopupStyle
        self.popup_style=PopupStyle(self)
        self.app.installEventFilter(self);self.app.screenAdded.connect(self.topology);self.app.screenRemoved.connect(self.topology);self.topology();m=host.menus[6];first=m.actions()[0];a=m.addAction('显示与缩放…',self.edit);m.insertAction(first,a);z=QMenu('界面缩放',m);m.insertMenu(first,z)
        for n in LEVELS:z.addAction(f'{n}%',lambda checked=False,x=n:self.change(host,x))
        z.addSeparator();z.addAction('放大    Ctrl++',lambda:self.zoom(host,1));z.addAction('缩小    Ctrl+-',lambda:self.zoom(host,-1));z.addAction('恢复 100%    Ctrl+0',lambda:self.change(host,100));m.insertSeparator(first)
    def topology(self,*_):
        for s in self.app.screens():
            if s not in self._screens:
                self._screens.add(s);s.availableGeometryChanged.connect(self.refresh);s.logicalDotsPerInchChanged.connect(self.refresh)
        self._screens=set(self.app.screens());self.refresh()
    def belongs(self,w):
        if not isinstance(w,(QMainWindow,QDockWidget,QDialog)) or isinstance(w,(QMessageBox,QFileDialog)) or not w.isWindow():return False
        return w is self.host or w is getattr(self.host,'engine',None) or w in getattr(self.host,'extra',[]) or (w.parentWidget() is not None and self.belongs(w.parentWidget().window()))
    def key(self,s):return 'display/'+(screen_id(s) if self.separate else 'common')
    def prefs(self,s):
        if self.preview and self.preview[0]==screen_id(s):return self.preview[1]
        try:
            v=json.loads(self.ini.value(self.key(s),self.ini.value('display/common','{}')));return clean(v if isinstance(v,dict) else {})
        except Exception:return DEFAULT.copy()
    def change(self,w,n):
        s=w.screen();p=self.prefs(s);p['zoom']=n;self.store(s,p);self.host.statusBar().showMessage(f'{s.name()} · 软件缩放 {n}%',2500)
    def store(self,s,p):
        self.ini.setValue('display/perScreen',self.separate);self.ini.setValue(self.key(s),json.dumps(clean(p)));self.ini.sync();self.refresh()
    def zoom(self,w,d):
        n=self.prefs(w.screen())['zoom'];seq=LEVELS if d>0 else LEVELS[::-1];self.change(w,next((x for x in seq if (x-n)*d>0),n))
    def refresh(self,*_):
        for w in self.app.topLevelWidgets():
            if self.belongs(w) and w.isVisible():self.schedule(w,True)
    def schedule(self,w,force=False):
        if not isValid(w):return
        if force:w._dpi_key=None
        if w in self.pending:return
        self.pending[w]=1
        def later():
            self.pending.pop(w,None)
            if isValid(self) and isValid(w) and w.isVisible() and w.isWindow():self.apply(w)
        QTimer.singleShot(35,later)
    def eventFilter(self,obj,e):
        t=e.type();E=QEvent.Type
        if self.running or not isinstance(obj,QWidget):return False
        if t==E.MouseButtonRelease and obj.isWindow() and self.belongs(obj) and not obj.screen().availableGeometry().intersects(obj.frameGeometry()):self.schedule(obj,True)
        if t in (E.KeyPress,E.Wheel) and e.modifiers() & Qt.ControlModifier:
            w=obj.window()
            if not self.belongs(w) or self.preview:return False
            if t==E.Wheel:
                if e.angleDelta().y():self.zoom(w,1 if e.angleDelta().y()>0 else -1);return True
            elif e.key() in (Qt.Key_Plus,Qt.Key_Equal,Qt.Key_Minus,Qt.Key_0):
                if e.key()==Qt.Key_0:self.change(w,100)
                else:self.zoom(w,-1 if e.key()==Qt.Key_Minus else 1)
                return True
        if t==E.Show and isinstance(obj,QDockWidget) and not getattr(obj,'_track_dock',False) and self.belongs(obj.window()):
            obj._track_dock=True
            def docking(floating):
                if not isValid(self) or not isValid(obj):return
                if not floating:obj.setStyleSheet(obj.styleSheet().split('/*BL2*/')[0]);obj._dpi_key=None
                self.schedule(obj.window(),True)
            obj.topLevelChanged.connect(docking)
        if t==E.Show and isinstance(obj,(QTableView,QTreeView,QDockWidget)):
            w=obj.window()
            if self.belongs(w):self.schedule(w,True)
        if t in (E.Show,E.Resize,E.DevicePixelRatioChange,E.ScreenChangeInternal,E.WindowStateChange) and obj.isWindow() and self.belongs(obj):
            h=obj.windowHandle()
            if h and getattr(obj,'_dpi_handle',None)!=h:
                obj._dpi_handle=h;h.screenChanged.connect(lambda s,w=obj:self.schedule(w,True) if isValid(w) else None)
            self.schedule(obj,t!=E.Resize)
        return False
    def apply(self,w,area=None):
        if self.running:return
        s=w.screen() or self.app.primaryScreen();area=area or s.availableGeometry();p=self.prefs(s);z=p['zoom']/100;sw=min(w.width(),area.width())/z;sh=min(w.height(),area.height())/z;small=p['auto'] and (sw<1280 or sh<720);tiny=p['auto'] and (sw<1024 or sh<600);density=0 if small else p['density'];ui=round(p['ui']*z);hx=round(p['hex']*z);pad=max(1,round((1,3,5)[density]*z));f=QFont('Microsoft YaHei UI');f.setPixelSize(ui);fm=QFontMetrics(f);line=fm.height();key=(screen_id(s),s.devicePixelRatio(),area.width(),area.height(),tuple(p.values()),small,tiny)
        if getattr(w,'_dpi_key',None)==key:return
        self.running=True
        try:
            w._dpi_key=key;w.setProperty('hexPx',hx);rh=max(line+pad*2,QFontMetrics(data_font(w)).height()+4,round((p['row']+(-4,0,5)[density])*z));dark=self.host.ini.value('dark',False,type=bool)
            raw=w.styleSheet().split('/*BL2*/')[0];css=f'/*BL2*/ QWidget{{font-size:{ui}px;}} QTreeView::item{{height:{rh}px;}} QHeaderView::section{{padding:{pad}px;}} QComboBox,QLineEdit,QPushButton{{padding:{pad}px {max(2,pad*2)}px;min-height:{line}px;}} QToolButton{{padding:{pad}px {pad+1}px;}} QTabBar::tab{{padding:{pad}px {pad*2}px;}} QDockWidget::title{{padding:{pad}px;}}'
            if p['contrast']:
                fg,bg,grid=('#ffffff','#0d1722','#879eb3') if dark else ('#09121a','#ffffff','#8b9aaa');css+=f' QWidget:enabled{{color:{fg};}} QAbstractItemView{{color:{fg};background:{bg};gridline-color:{grid};selection-background-color:#00539b;selection-color:white;}} QHeaderView::section{{border:1px solid {grid};}}'
            w._dpi_manager=self
            if isinstance(w,QDialog) and not getattr(w,'_display_panel',False):wrap_dialog(w)
            if isinstance(w,QMainWindow) and w is not self.host and not hasattr(w,'_dpi_scroll'):
                body=w.takeCentralWidget()
                if body:
                    sc=QScrollArea();sc.setWidgetResizable(True);sc.setFrameShape(QScrollArea.NoFrame);sc.setWidget(body);sc.setMinimumSize(0,0);sc.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);w.setCentralWidget(sc);body.show();sc.show();sc.setMinimumHeight(185);w._dpi_scroll=sc
                    if hasattr(w,"bottom") and not w.bottom.isFloating():w.resizeDocks([w.bottom],[min(300,w.height()//3)],Qt.Vertical)
                    dock=getattr(w,'right',None)
                    if dock:
                        content=dock.widget();content.setParent(None);pane=QScrollArea();pane.setWidgetResizable(True);pane.setFrameShape(QScrollArea.NoFrame);pane.setWidget(content);pane.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);dock.setWidget(pane);dock.setMinimumSize(100,80)
            if getattr(w,'_display_panel',False):return
            if w.styleSheet()!=raw+css:w.setStyleSheet(raw+css)
            for bar in w.findChildren(QToolBar):
                if bar.window()!=w:continue
                for b in bar.findChildren(QToolButton):
                    if b.icon().isNull() or not b.text():continue
                    side=round((20 if small else 29)*z);b.setIconSize(QSize(side,side));b.setToolTip(b.text());b.setToolButtonStyle(Qt.ToolButtonIconOnly if tiny else Qt.ToolButtonTextBesideIcon if small else Qt.ToolButtonTextUnderIcon)
                    if b.maximumHeight()==b.minimumHeight():b.setFixedSize(max(side+10,b.sizeHint().width()),max(side+10,b.sizeHint().height()))
            for t in w.findChildren(QTableView):
                if isinstance(t,QHeaderView) or t.window()!=w:continue
                h=t.verticalHeader();h.setMinimumSectionSize(min(18,rh));h.setDefaultSectionSize(rh);t.horizontalHeader().setMinimumHeight(line+pad*2+3);t.viewport().update()
                if isinstance(t.property('hexColumn'),int):
                    factor=ui/13
                    old_factor=getattr(t,'_dpi_cols',1.0)
                    if abs(factor-old_factor)>0.001:
                        for col in (0,1,2,4,5,6,7,8,9):
                            if not t.isColumnHidden(col):t.setColumnWidth(col,round(t.columnWidth(col)*factor/old_factor))
                        t._dpi_cols=factor
                    i=t.property('hexColumn');old=getattr(t,'_dpi_data_width',None);cw=t.columnWidth(i)
                    if cw and (old is not None or cw in (246,1550)):
                        target=step(t)*(64 if cw>1000 and old is None else 8)+10 if old is None else round(cw*step(t)/old)
                        t.setColumnWidth(i,max(60,target))
                    t._dpi_data_width=step(t)
            for c in w.findChildren(QWidget):
                if c.window()!=w:continue
                if isinstance(c,(QAbstractSpinBox,QLineEdit,QPushButton,QComboBox)) and 0<c.minimumWidth()==c.maximumWidth():
                    if not hasattr(c,'_dpi_width'):c._dpi_width=c.width()
                    c.setFixedWidth(max(c.sizeHint().width() if isinstance(c,QAbstractSpinBox) else 0,round(c._dpi_width*z)))
            if isinstance(w,QDockWidget) and w is not self.host.device:w.setMinimumWidth(220 if small else 410)
            if w is self.host:
                d=w.device;d.setMinimumWidth(min(320,max(180,int(205*z))));d.setMaximumWidth(max(d.minimumWidth(),int((245 if small else 405)*z)));w.tree.setMinimumWidth(0)
                for i in (1,2):w.tree.setColumnWidth(i,max(40,fm.horizontalAdvance('启动')+14))
                for d in w.views.values():
                    if not d.isFloating():d.setMinimumWidth(220 if small else 410)
            if w.layout():w.layout().activate()
            if w is self.host and tiny and (w.minimumSizeHint().width()>area.width()-24 or w.minimumSizeHint().height()>area.height()-64):
                if not getattr(w,'_roomy',None):w._roomy=w.saveState(9)
                docks=[d for d in w.views.values() if not d.isFloating() and not d.isHidden()]
                if len(docks)>1:
                    for d in docks[1:]:w.tabifyDockWidget(docks[0],d)
                    docks[0].raise_()
                if w.minimumSizeHint().width()>area.width()-24 and not w.device.isFloating():w.device.hide()
                w.layout().activate()
            elif w is self.host and not tiny and getattr(w,'_roomy',None):
                state=w._roomy;w._roomy=None;w.restoreState(state,9);w.layout().activate()
            if self.app.mouseButtons()==Qt.NoButton:clamp(w,area)
            else:QTimer.singleShot(300,w,lambda:self.schedule(w,True))
            w.update()
        finally:self.running=False
    def edit(self):
        w=self.host;s=w.screen();orig=self.prefs(s);d=QDialog(w);d._display_panel=True;d.setStyleSheet('QWidget{font-size:13px;} QSpinBox,QComboBox,QPushButton{min-height:20px;padding:2px}');d.setWindowTitle('显示与缩放');l=QVBoxLayout(d);area=s.availableGeometry();l.addWidget(QLabel(f'{s.name()}   ·   Windows {s.devicePixelRatio()*100:g}%   ·   可用 {area.width()} × {area.height()}\n系统 DPI 由 Qt 自动跟随；以下是额外的软件设置。'));form=QFormLayout();l.addLayout(form);vals={}
        for k,n,lo,hi in [('zoom','界面缩放',80,200),('ui','界面字号（逻辑像素）',11,22),('hex','DATA 字号（逻辑像素）',11,26),('row','表格基础行高',18,42)]:
            a=QSpinBox();a.setRange(lo,hi);a.setValue(orig[k]);form.addRow(n,a);vals[k]=a
            if k=='zoom':a.setSuffix(' %');a.setSingleStep(5)
        density=QComboBox();density.addItems(['紧凑','标准','宽松']);density.setCurrentIndex(orig['density']);form.addRow('界面密度',density)
        for k,n in [('auto','小屏自动紧凑'),('contrast','增强对比度'),('separate','分别记忆每台显示器')]:
            a=QCheckBox(n);a.setChecked(self.separate if k=='separate' else orig[k]);vals[k]=a;l.addWidget(a)
        sample=QLabel('E8 03 DC 05 03 01 8A 2F');sample.setWordWrap(True);sample.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);sample.setMinimumWidth(240);l.addWidget(sample);l.addWidget(QLabel('Ctrl + 滚轮 / 加减键调整；Ctrl + 0 恢复 100%。'))
        buttons=QDialogButtonBox();reset=buttons.addButton('默认值',QDialogButtonBox.ResetRole);buttons.addButton('取消',QDialogButtonBox.RejectRole);buttons.addButton('应用',QDialogButtonBox.AcceptRole);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);l.addWidget(buttons)
        dial_id=screen_id(s)
        def values():return dict({k:a.value() if isinstance(a,QSpinBox) else a.isChecked() for k,a in vals.items() if k!='separate'},density=density.currentIndex())
        def preview():
            p=values();self.preview=dial_id,p;sample.setStyleSheet(f"font:{round(p['hex']*p['zoom']/100)}px Consolas");self.schedule(w,True)
        def defaults():
            for k,a in vals.items():
                if isinstance(a,QSpinBox):a.setValue(DEFAULT[k])
                else:a.setChecked(DEFAULT.get(k,True))
            density.setCurrentIndex(1)
        for a in vals.values():(a.valueChanged if isinstance(a,QSpinBox) else a.toggled).connect(preview)
        density.currentIndexChanged.connect(preview);reset.clicked.connect(defaults);preview();ok=d.exec();self.preview=None
        if ok:self.separate=vals['separate'].isChecked();self.store(w.screen(),values())
        else:self.refresh()
        d.deleteLater()
