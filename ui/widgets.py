from fractions import Fraction
from PySide6.QtCore import Qt,QAbstractTableModel,QModelIndex,QThread,Signal
from PySide6.QtWidgets import QTableView,QAbstractItemView,QApplication,QWidget
from PySide6.QtGui import QPainter,QColor,QPen,QKeySequence
from core.logs import convert,read

class Model(QAbstractTableModel):
    def flags(self,index):return super().flags(index)|Qt.ItemIsDragEnabled if getattr(self,"frame_drag",False) else super().flags(index)
    def __init__(self,names):
        super().__init__();self.headers=names.split();self.rows=[]
    def rowCount(self,parent=QModelIndex()):return 0 if parent.isValid() else len(self.rows)
    def columnCount(self,parent=QModelIndex()):return len(self.headers)
    def data(self,index,role=Qt.DisplayRole):
        if role in (Qt.DisplayRole,Qt.ToolTipRole) and index.isValid():return str(self.rows[index.row()][index.column()])
    def headerData(self,section,orientation,role=Qt.DisplayRole):
        if role==Qt.DisplayRole:return self.headers[section] if orientation==Qt.Horizontal else str(section+1)
    def replace(self,rows):
        self.beginResetModel();self.rows=rows;self.endResetModel()

class Grid(QTableView):
    def __init__(self,headers):
        super().__init__();self.store=Model(headers);self.setModel(self.store)
        self.setSelectionBehavior(QAbstractItemView.SelectRows);self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.verticalHeader().setDefaultSectionSize(37);self.setAlternatingRowColors(True);self.setShowGrid(False)
        self.horizontalHeader().setStretchLastSection(True);self.setColumnWidth(0,170)
    def keyPressEvent(self,e):
        if e.matches(QKeySequence.Copy) and self.currentIndex().isValid():
            QApplication.clipboard().setText('\t'.join(map(str,self.store.rows[self.currentIndex().row()])));return
        super().keyPressEvent(e)

class Job(QThread):
    result=Signal(object);error=Signal(str)
    def __init__(self,source,target=None,page=0,query=''):
        super().__init__();self.source=source;self.target=target;self.page=page;self.query=query.strip().lower();self.events=[]
    def run(self):
        try:
            if self.target:self.result.emit(convert(self.source,self.target));return
            out=[];offset=self.page*1000;matches=0
            import re
            exact=int(self.query,16) if re.fullmatch(r'(?:0x)?[0-9a-f]{1,8}',self.query) and self.query!='fd' else None
            for f in read(self.source,self.events):
                if self.isInterruptionRequested():return
                if exact is not None and f.aid!=exact:continue
                if exact is None and self.query and self.query not in f"{hex(f.aid)} {'rx' if f.rx else 'tx'} {'ext' if f.ext else 'std'} {'fd' if f.fd else 'can'}":continue
                matches+=1
                if matches<=offset:continue
                if len(out)==1000:break
                out.append(f)
            self.result.emit((out,matches>offset+1000,self.page,self.source,self.query))
        except Exception as exc:self.error.emit(str(exc))

class Trace(QWidget):
    def __init__(self):
        super().__init__();self.samples=[];self.setMinimumHeight(120)
    def paintEvent(self,event):
        p=QPainter(self);w=self.width()-20;h=self.height()-36
        if not self.samples:p.drawText(10,24,'选择信号后采样');return
        lo=min(self.samples);hi=max(self.samples);p.drawText(10,18,f'MIN {lo}     MAX {hi}     n={len(self.samples)}')
        p.setPen(QPen(QColor('#3983eb'),2));last=None
        for i,v in enumerate(self.samples):
            pt=(10+int(i*w/max(1,len(self.samples)-1)),26+int(h*(Fraction(hi)-Fraction(v))/(Fraction(hi)-Fraction(lo) or 1)))
            if last:p.drawLine(*last,*pt)
            last=pt
        p.end()
