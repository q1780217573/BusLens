from pathlib import Path
from queue import Empty
from threading import Event
import time
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QComboBox,QPushButton,QTableWidget,QTableWidgetItem,QPlainTextEdit,QMessageBox,QApplication,QHeaderView)
from core.codec import decode_message,pack_message
from core.logs import Frame
from .channels import row

class Composer(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.pending=None;self.cancel=Event();v=QVBoxLayout(self);v.setSpacing(12);v.setContentsMargins(18,14,18,14)
        title=QLabel('报文发送   /   离线组帧');title.setObjectName('heading');row(v,title,('打开 DBC',w.browse),('取当前解析帧',self.snapshot))
        self.files=QLabel();self.files.setTextFormat(Qt.PlainText);v.addWidget(self.files)
        self.messages=QComboBox();self.messages.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.messages.setMinimumContentsLength(22);self.messages.setMinimumWidth(250);self.messages.currentIndexChanged.connect(self.load)
        self.ident=QLineEdit();self.ident.setPlaceholderText('0x ID');self.ident.setMaximumWidth(130);self.ext=QComboBox();self.ext.addItems(['标准帧','扩展帧']);self.kind=QComboBox();self.kind.addItems(['CAN','CAN FD','CAN FD + BRS'])
        row(v,self.messages,self.ident,self.ext,self.kind,('数据清零',self.zero))
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['信号名','物理值 · 双击编辑','单位','Raw','枚举']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch);self.table.setColumnWidth(1,180);self.table.verticalHeader().setDefaultSectionSize(38);self.table.setAlternatingRowColors(True);self.table.itemChanged.connect(self.update_signal);v.addWidget(self.table,1)
        self.text=QPlainTextEdit();self.text.setPlaceholderText('输入 HEX 字节，或选择 DBC 报文后编辑上方物理值');self.text.setFixedHeight(100);self.text.textChanged.connect(self.inspect);v.addWidget(self.text)
        self.note=QLabel();self.note.setWordWrap(True);self.note.setTextFormat(Qt.PlainText);row(v,self.note,('复制 DATA',self.copy),('复制 ID + DATA',lambda:self.copy(True)))
        self.target=QComboBox();self.send=QPushButton('发送一次…');self.send.clicked.connect(self.request);row(v,QLabel('目标通道'),self.target,self.send)
        self.feedback=QLabel('未连接也能生成和复制。仅正常模式通道可实际发送。');v.addWidget(self.feedback)
        self.timer=QTimer(self);self.timer.timeout.connect(self.targets);self.timer.start(250);self.frame=None;self.send.setEnabled(False);self.messages.addItem("原始帧 · 自定义 HEX",None);self.ident.textChanged.connect(self.inspect);self.ext.currentIndexChanged.connect(self.inspect);self.kind.currentIndexChanged.connect(self.inspect)
    def database(self,path):
        self.files.setText('当前 DBC   ·   '+Path(path).name);self.messages.blockSignals(True);self.messages.clear();self.messages.addItem('原始帧 · 自定义 HEX',None)
        for k,m in sorted(self.w.db.items()):self.messages.addItem(f"0x{k[0]:X}  {'EXT' if k[1] else 'STD'}    {m['name']}   ·   {m['dlc']} B",k)
        self.messages.blockSignals(False);self.ident.clear();self.text.clear();self.load()
    def key(self):
        k=self.messages.currentData();return tuple(k) if k else None
    def load(self,*_):
        k=self.key();self.ident.setReadOnly(bool(k));self.ext.setEnabled(not k)
        if k:
            self.ident.setText(hex(k[0]));self.ext.setCurrentIndex(int(k[1]));self.kind.setCurrentIndex(int(self.w.db[k]['dlc']>8));self.zero()
        else:self.inspect()
    def zero(self):
        k=self.key();n=self.w.db[k]['dlc'] if k else 8;self.text.setPlainText(bytes(n).hex(' ').upper())
    def snapshot(self):
        k=self.w.current
        if not k:return self.note.setText('请先在分析页选中有效报文')
        idx=next(i for i in range(1,self.messages.count()) if tuple(self.messages.itemData(i))==k)
        self.messages.setCurrentIndex(idx)
        if self.w.workspace.log_mode and 0<=self.w.workspace.row<len(self.w.frames):
            a=self.w.frames[self.w.workspace.row];self.kind.setCurrentIndex(2 if a.brs else int(a.fd))
        self.text.setPlainText(self.w.data.hex(' ').upper())
    def inspect(self,*_):
        self.frame=None;self.table.blockSignals(True);self.table.setRowCount(0);self.send.setEnabled(False)
        try:
            data=bytes.fromhex(self.text.toPlainText());k=self.key();aid=int(self.ident.text(),16);fd=self.kind.currentIndex();rows=decode_message(data,self.w.db[k]) if k else []
            self.frame=Frame(0,aid,data,bool(self.ext.currentIndex()),bool(fd),False,fd==2)
            self.table.setRowCount(len(rows))
            for i,(s,v,x) in enumerate(rows):
                for j,val in enumerate((s['name'],format(x,'.14g') if isinstance(x,float) else str(x),s['unit'],str(v),s['enums'].get(v,''))):
                    item=QTableWidgetItem(val)
                    if j!=1:item.setFlags(item.flags()&~Qt.ItemIsEditable)
                    self.table.setItem(i,j,item)
            self.note.setText(f'0x{aid:X}   ·   {len(data)} B   ·   生成就绪')
        except Exception as e:self.note.setText('请填写合法的十六进制 ID 和 DATA' if not self.ident.text() else str(e))
        finally:self.table.blockSignals(False)
    def update_signal(self,item):
        if item.column()!=1 or not self.frame:return
        name=self.table.item(item.row(),0).text();value=item.text().strip()
        try:
            m=self.w.db[self.key()];s=next(x for x in m['signals'] if x['name']==name)
            if s['min']<s['max'] and not s['min']<=float(value)<=s['max']:raise ValueError(f"{name} 定义范围 {s['min']} ~ {s['max']}")
            new=pack_message(m,{name:value},self.frame.data)
        except Exception as e:self.inspect();self.note.setText('未应用修改：'+str(e));return
        self.text.setPlainText(new.hex(' ').upper())
    def copy(self,include=False):
        if not self.frame:return self.note.setText('报文格式无效，未复制')
        self.w.workspace.copy((f'0x{self.frame.aid:X} ' if include else '')+self.frame.data.hex(' ').upper())
    def targets(self):
        if not hasattr(self.w,'channels'):return
        if self.pending:
            try:
                err=self.pending[1].get_nowait();self.feedback.setText(err or '驱动已受理 · 不代表 ECU 已收到');self.pending=None
            except Empty:
                if not self.pending[0].worker.is_alive():self.feedback.setText('通道已断开，请核实发送结果');self.pending=None
        items=[(self.w.channels.label(s.index),s.index) for s in self.w.channels.sessions.values() if s.ready and not s.p.passive]
        if items!=getattr(self,'items',None):
            self.items=items;self.target.clear();self.target.addItem('请选择在线正常模式通道' if items else '离线 · 仅组帧与复制',None)
            for label,index in items:self.target.addItem(label,index)
        s=self.w.channels.sources.get(self.target.currentData());self.send.setEnabled(bool(not self.pending and s and not s.owner and s.ready and not s.p.passive and self.frame and (s.p.fd or not self.frame.fd)))
    def request(self):
        self.targets();f=self.frame;s=self.w.channels.sources.get(self.target.currentData())
        if not self.send.isEnabled() or not f or not s:return
        if QMessageBox.question(self,'确认物理单帧发送',f'{s.p.channel} · {self.kind.currentText()} · {self.ext.currentText()}\n0x{f.aid:X}   {len(f.data)} B\n{f.data.hex(" ").upper()}\n仅用于授权台架。确认发送一次？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        if self.pending or self.target.currentData()!=s.index or s.owner or not s.ready or s.done.is_set() or s.p.passive or self.w.channels.sources.get(s.index) is not s or f!=self.frame:return
        self.cancel=Event()
        try:self.pending=(s,s.submit(f,self.cancel))
        except Exception as exc:self.feedback.setText(str(exc));return
        self.send.setEnabled(False);self.feedback.setText('等待驱动返回…')

    def use_frame(self,f):
        idx=next((i for i in range(1,self.messages.count()) if tuple(self.messages.itemData(i))==(f.aid,f.ext)),0)
        self.messages.setCurrentIndex(idx);self.ident.setText(hex(f.aid));self.ext.setCurrentIndex(int(f.ext));self.kind.setCurrentIndex(2 if f.brs else int(f.fd));self.text.setPlainText(f.data.hex(' ').upper())
