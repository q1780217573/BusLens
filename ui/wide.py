from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QComboBox,QLabel,QPushButton,QApplication
from core.precision import hexraw,text

def show_value(parent,s,v,x):
    d=QDialog(parent);d.setWindowTitle(f"{s['name']} · {s['length']} bit");d.resize(600,390);lay=QVBoxLayout(d)
    lay.addWidget(QLabel('以下为信号数值（高位在前），不是总线字节序。'))
    mode=QComboBox();mode.addItems(['Raw HEX','Raw DEC','Raw BIN','完整物理值']);lay.addWidget(mode)
    box=QPlainTextEdit();box.setReadOnly(True);box.setStyleSheet('font-family: Consolas');lay.addWidget(box)
    copy=QPushButton('复制完整值');lay.addWidget(copy)
    values=[hexraw(s,v),str(v),format(v & s['plan'].mask,f"0{s['length']}b"),text(x)]
    def update(i):
        value=values[i]
        if i in (0,2):
            t=value[2:] if i==0 else value;step=2 if i==0 else 8;t=t.zfill(((len(t)+step-1)//step)*step)
            value='\n'.join(' '.join(t[j:j+step] for j in range(start,min(start+8*step,len(t)),step)) for start in range(0,len(t),step*8))
        box.setPlainText(value)
    mode.currentIndexChanged.connect(update);copy.clicked.connect(lambda:QApplication.clipboard().setText(values[mode.currentIndex()]));update(0);d.exec()
