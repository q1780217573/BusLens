"""Message and signal search. Never change task bytes or transmit from the search field."""
from PySide6.QtWidgets import QLineEdit,QLabel,QListWidget,QListWidgetItem,QAbstractItemView,QHBoxLayout,QToolButton
from PySide6.QtCore import QObject,Qt,QEvent
import re

class Finder(QObject):
    def __init__(self,t):
        super().__init__(t);self.t=t;self.rows=[];self.hits={};self.query=QLineEdit();self.query.setPlaceholderText('消息名 / ID / 发送者 / 信号名 / 中文注释');self.query.setClearButtonEnabled(True)
        self.result=QListWidget();self.result.setMaximumHeight(138);self.result.setAlternatingRowColors(True);self.result.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded);self.tip=QLabel();self.tip.setWordWrap(True)
        l=t.messages.parentWidget().layout();l.insertWidget(1,t.dbname);l.insertWidget(2,self.query);l.insertWidget(3,self.tip);l.addWidget(self.result);self.result.hide()
        self.query.textChanged.connect(self.search);self.result.itemClicked.connect(self.select);self.result.itemDoubleClicked.connect(self.add);self.query.installEventFilter(self);self.result.installEventFilter(self);self.refresh()
    def eventFilter(self,obj,e):
        if e.type()==QEvent.KeyPress and e.key() in (Qt.Key_Return,Qt.Key_Enter):
            if self.result.count():
                i=max(0,self.result.currentRow());self.result.setCurrentRow(i);a=self.result.item(i)
                if obj is self.query:self.select(a);self.result.setFocus()
                else:self.add(a)
            return True
        return super().eventFilter(obj,e)
    def refresh(self):
        self.rows=[]
        for i,k in enumerate(self.t.keys):
            m=self.t.w.db[k];fields=[(j,s['name'],s.get('comment') or '') for j,s in enumerate(m['signals'])];self.rows.append((i,k,m['name'],m.get('transmitter') or '',fields))
        self.search(self.query.text())
    def search(self,value):
        t=self.t;q=value.strip().casefold();self.result.clear();self.hits.clear();self.preferred=None;count=0;total=0
        byid=int(q,16) if re.fullmatch(r'(?:0x)?[0-9a-f]{1,8}',q) else None
        self.result.setUpdatesEnabled(False);t.messages.setUpdatesEnabled(False)
        try:
            for i,k,name,tx,fields in self.rows:
                matched=[] if not q else [(j,n,c) for j,n,c in fields if q in n.casefold() or q in c.casefold()]
                visible=not q or byid==k[0] or q in name.casefold() or q in tx.casefold() or bool(matched)
                t.messages.setRowHidden(i,not visible);count+=int(visible)
                if not matched:continue
                self.hits[k]=matched;total+=len(matched)
                for j,n,c in matched:
                    line=f'{n}  ·  {name}  0x{k[0]:X} '+('EXT' if k[1] else 'STD');a=QListWidgetItem(line);a.ref=(i,k,j);a.setToolTip(line+'\n'+c);self.result.addItem(a)
        finally:t.messages.setUpdatesEnabled(True);self.result.setUpdatesEnabled(True)
        self.tip.setVisible(bool(q));self.result.setVisible(bool(total));self.tip.setText(f'{count} 条消息 · {total} 个信号'+('　双击下方信号加入并定位' if total else ''))
    def select(self,a):
        i,k,j=a.ref;self.preferred=(k,j);self.t.messages.selectRow(i);self.t.messages.scrollToItem(self.t.messages.item(i,1));self.locate(k)
    def add(self,a):
        if self.t.active:return
        self.select(a);self.t.insert(a.ref[0])
    def locate(self,k):
        t=self.t
        if t.active or k not in self.hits:return
        i=next((i for i,f in enumerate(t.frames) if (f.aid,f.ext)==k),-1)
        if i<0:return
        j=self.preferred[1] if self.preferred and self.preferred[0]==k else self.hits[k][0][0]
        t.grid.selectRow(i);t.select(i);cell=t.signals.item(j,1)
        if cell:
            t.signals.setCurrentCell(j,1);t.signals.selectRow(j);t.signals.scrollToItem(cell,QAbstractItemView.PositionAtCenter)

def install_search(t):t.finder=Finder(t)
