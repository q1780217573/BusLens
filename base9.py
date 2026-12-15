from pathlib import Path
import sys, json, math, time, weakref
from PySide6.QtCore import Qt, QTimer, QSize, Signal, QObject, QSettings, QStandardPaths
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QAction, QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QDockWidget,QToolBar,QToolButton,QLabel,QMenu,QVBoxLayout,QHBoxLayout,QPushButton,QTreeWidget,QTreeWidgetItem,QTableWidget,QTableWidgetItem,QHeaderView,QLineEdit,QComboBox,QCheckBox,QDialog,QDialogButtonBox,QFormLayout,QAbstractItemView,QTabWidget,QInputDialog,QMessageBox,QSpinBox)
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parents[1]/'数据/BusLens/V4.0.0'
LEFT=Qt.LeftDockWidgetArea; RIGHT=Qt.RightDockWidgetArea
TYPES=['CAN 视图','CAN DBC 视图','CAN 曲线视图']
CHANNELS=['CAN1','CAN2','CAN3','CAN4']
ICONS=[('M4 7h24v17H4zM8 12h16M8 18h3m4 0h3m4 0h2M11 24v4m10-4v4','#1775ad'),('M3 5h26v22H3zM3 11h26M12 11v16','#506ba0'),('M4 5h19v11M4 5v21h12M4 11h19M10 11v15M23 17v12m-6-6h12','#00876e'),('M4 10h23l-6-6M28 22H5l6 6','#0d88a0'),('M3 17h6l4-11 6 21 4-10h6','#8858bf'),('M4 11h24v16H4zM11 11V6h10v5M4 17h24M14 16v4h4v-4','#be7629'),('M5 8h6m5 0h11M5 16h13m5 0h4M5 24h5m5 0h12M11 5v6m12 2v6M10 21v6','#426683'),('M16 3a13 13 0 1 0 .01 0M12 12c0-7 12-6 8 1l-4 4v1m0 5v.3','#2778b8')]
def icon(i):
    from display import svg_icon
    return svg_icon(*ICONS[i])
def button(title,fn):
    b=QPushButton(title);b.clicked.connect(lambda _=False:fn());return b
def row(layout,*items):
    r=QHBoxLayout();r.setSpacing(5);layout.addLayout(r)
    for x in items:
        if x is None:r.addStretch()
        else:r.addWidget(QLabel(x) if isinstance(x,str) else x)
    return r
def combo(values):
    c=QComboBox();c.addItems(values);return c
def table(cols):
    t=QTableWidget(0,len(cols));t.setHorizontalHeaderLabels(cols);t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(24);t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.setAlternatingRowColors(True);t.setShowGrid(False);return t
def fill(t,r,values):
    if r==t.rowCount():t.insertRow(r)
    for j,x in enumerate(values):
        a=t.item(r,j)
        if not a:a=QTableWidgetItem();t.setItem(r,j,a)
        a.setText(str(x))
        if j==3:a.setFont(QFont('Consolas',10))

class SimBus(QObject):
    batch=Signal(object); changed=Signal()
    def __init__(self):
        super().__init__();self.online=set();self.cfg={};self.n=0;self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(150)
    def set(self,ch,on):
        (self.online.add if on else self.online.discard)(ch);self.changed.emit()
    def tick(self):
        if not self.online:return
        self.n+=1;out=[]
        for ch in sorted(self.online):
            i=CHANNELS.index(ch);v=round(850+250*math.sin(self.n/16+i));rpm=1200+v;stamp=time.strftime('%H:%M:%S')+f'.{time.time_ns()//1000000%1000:03}'
            for aid,name,data,signals in [('214','VehicleStatus',v.to_bytes(2,'little')+rpm.to_bytes(2,'little')+bytes([3,1,138,self.n%16]),[('VehicleSpeed',v,v/10,'km/h'),('EngineRPM',rpm,rpm,'rpm')]),('301','PowerState',bytes([1,135+i,self.n%256,0,0,0,0,0]),[('BatteryVoltage',135+i,(135+i)/10,'V')])]:
                out.append((ch,aid,name,data.hex(' ').upper(),stamp,signals))
        self.batch.emit(out)

class Plot(QWidget):
    def __init__(self):super().__init__();self.points={};self.setMinimumHeight(75)
    def paintEvent(self,event):
        p=QPainter(self);w,h=self.width(),self.height();p.fillRect(self.rect(),QColor('#fbfdff'));p.setPen(QColor('#d9e3ef'))
        for i in range(1,10):p.drawLine(w*i//10,0,w*i//10,h);p.drawLine(0,h*i//10,w,h*i//10)
        p.setRenderHint(QPainter.Antialiasing)
        for ch,ys in self.points.items():
            i=CHANNELS.index(ch);p.setPen(QPen(QColor(['#1474ce','#008766','#bb651b','#844ec1'][i]),2));p.drawText(10+i*112,17,f'{ch}  {ys[-1]:.1f}')
            for j in range(1,len(ys)):p.drawLine((j-1)*w//149,int(h-(ys[j-1]-45)*(h-20)/80),j*w//149,int(h-(ys[j]-45)*(h-20)/80))
        p.end()

class View(QWidget):
    def __init__(self,bus,kind,state):
        super().__init__();self.bus=bus;self.kind=kind;self.count=0;self.keys={};self.latest={};self.last={};self.frozen=False
        lay=QVBoxLayout(self);lay.setContentsMargins(4,3,4,3);lay.setSpacing(3);self.channel=combo(['全部通道']+CHANNELS);self.channel.setCurrentText(state.get('channel','全部通道'));self.query=QLineEdit(state.get('filter',''));self.query.setPlaceholderText('ID / 名称');self.query.setMaximumWidth(155);self.query.setMinimumWidth(54);self.pause=button('暂停显示',self.freeze);self.pause.setCheckable(True);self.mode=combo(['更新显示','逐帧显示']);self.mode.setCurrentIndex(state.get('mode',0));self.follow=QCheckBox('滚动');self.follow.setChecked(True)
        row(lay,self.channel,self.mode if kind==0 else ('报文 / 信号' if kind==1 else 'VehicleSpeed · km/h'),self.query,None,self.pause,button('清空',self.clear))
        if kind==0:
            self.grid=table(['通道','ID (Hex)','长度','数据 (Hex)','时间标识','方向','次数']);self.grid.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
            for i,x in enumerate([65,77,50,220,112,52,62]):self.grid.setColumnWidth(i,x)
        elif kind==1:
            self.grid=QTreeWidget();self.grid.setHeaderLabels(['消息 / 信号','ID / Raw','物理值','单位','时间 / 数据']);self.grid.setAlternatingRowColors(True)
            for i,x in enumerate([216,85,84,65]):self.grid.setColumnWidth(i,x)
        else:self.grid=Plot()
        lay.addWidget(self.grid,1);self.info=QLabel();row(lay,self.info,None,*([self.follow] if kind==0 else [button('展开',self.grid.expandAll),button('折叠',self.grid.collapseAll)] if kind==1 else []));self.clear();self.channel.currentIndexChanged.connect(self.clear);self.mode.currentIndexChanged.connect(self.clear);self.query.textChanged.connect(self.clear);bus.batch.connect(self.receive);bus.changed.connect(self.status)
    def state(self):return dict(kind=self.kind,channel=self.channel.currentText(),filter=self.query.text(),mode=self.mode.currentIndex())
    def status(self):
        online=self.bus.online if not self.channel.currentIndex() else self.bus.online & {self.channel.currentText()};status='已暂停显示' if self.frozen else '模拟中' if online else '等待启动通道';self.info.setText(f'{status}   |   匹配 {self.count} 帧   |   '+['逐帧保留最近 800 帧','内置演示数据库','最近 150 点 / 通道'][self.kind]);self.info.setStyleSheet('color:'+('#ac5700' if self.frozen else '#356180'))
    def freeze(self):
        self.frozen=self.pause.isChecked();self.pause.setText('继续显示' if self.frozen else '暂停显示');self.status()
        if not self.frozen and (self.kind==1 or (self.kind==0 and self.mode.currentIndex()==0)):
            for f in self.latest.values():self.draw(f)
    def clear(self,*_):
        self.count=0;self.keys.clear();self.latest.clear();self.last.clear();self.totals={}
        if self.kind==0:self.grid.setRowCount(0)
        elif self.kind==1:self.grid.clear()
        else:self.grid.points.clear();self.grid.update()
        self.status()
    def receive(self,batch):
        for f in batch:
            ch,aid,name,data,stamp,sigs=f
            if self.channel.currentIndex() and ch!=self.channel.currentText():continue
            if self.kind==2 and aid!='214':continue
            q=self.query.text().strip().lower().removeprefix('0x')
            if q and q not in (aid+' '+name+' '+' '.join(s[0] for s in sigs)).lower():continue
            self.count+=1;k=(ch,aid);self.totals[k]=self.totals.get(k,0)+1;self.latest[k]=f
            if not self.frozen:self.draw(f)
        if not self.frozen:self.status()
    def draw(self,f):
        ch,aid,name,data,stamp,sigs=f;k=(ch,aid);t=self.grid
        if self.kind==0:
            trace=self.mode.currentIndex()==1
            if trace and t.rowCount()>=800:t.removeRow(0)
            r=t.rowCount() if trace else self.keys.setdefault(k,t.rowCount());fill(t,r,[ch,aid,8,data,stamp,'Rx',self.totals[k]]);t.item(r,3).setForeground(QColor('#126cc4' if k in self.last and self.last[k]!=data else '#203040'));self.last[k]=data
            if trace and self.follow.isChecked():t.scrollToBottom()
        elif self.kind==1:
            if k not in self.keys:
                node=QTreeWidgetItem(t,[ch+' · '+name,'0x'+aid]);self.keys[k]=node
                for s in sigs:QTreeWidgetItem(node,[s[0]])
                node.setExpanded(True)
            node=self.keys[k];node.setText(4,stamp);node.setToolTip(4,data)
            for i,(n,raw,x,u) in enumerate(sigs):
                a=node.child(i);a.setText(1,str(raw));a.setText(2,str(x));a.setText(3,u)
        else:
            ys=t.points.setdefault(ch,[]);ys.append(sigs[0][2]);del ys[:-150];t.update()
