"""Per-window pinning without hiding an active tool or interrupting its timers."""
import sys,ctypes
from PySide6.QtCore import Qt,QTimer,QPoint,QSize
from PySide6.QtWidgets import (QDockWidget,QLabel,QWidget,QToolButton,QHBoxLayout,QMenu,QMainWindow,QSizePolicy,QPushButton,QApplication)
from shiboken6 import isValid


def pin(win,on):
    if not win.isWindow():return False
    if sys.platform=='win32':
        u=ctypes.WinDLL('user32',use_last_error=True);setpos=u.SetWindowPos;setpos.argtypes=[ctypes.c_void_p,ctypes.c_void_p]+[ctypes.c_int]*4+[ctypes.c_uint];setpos.restype=ctypes.c_int
        if not setpos(int(win.winId()),-1 if on else -2,0,0,0,0,0x0213):return False
        if not on:
            for other in QApplication.topLevelWidgets():
                if other is not win and getattr(other,'_pinned',False) and other.isVisible() and other.isWindow():
                    if not setpos(int(other.winId()),-1,0,0,0,0,0x0213):
                        other._pinned=False;other._pin_btn.setChecked(False);other._pin_btn.setText('置顶')
    else:
        handle=win.windowHandle()
        if not handle:return False
        handle.setFlag(Qt.WindowStaysOnTopHint,on)
    win._pinned=on;return True


def pin_button(win,parent):
    b=QToolButton(parent);b.setText('置顶');b.setCheckable(True);b.setToolTip('始终置顶 / 取消置顶 · 不改变通道及发送状态');b.setAutoRaise(True)
    def update(on):
        if not pin(win,on):b.setChecked(not on)
        b.setText('已置顶' if b.isChecked() else '置顶')
    b.clicked.connect(update);win._pin_btn=b;return b


def tool_pin(win):
    if hasattr(win,'_pin_btn'):return
    if isinstance(win,QMainWindow):win.statusBar().addPermanentWidget(pin_button(win,win))
    else:
        bar=QHBoxLayout();bar.setContentsMargins(0,0,0,0);bar.addStretch();bar.addWidget(pin_button(win,win));win.layout().insertLayout(0,bar)
        win.setWindowFlags(win.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)


class Caption(QWidget):
    def __init__(self,d):
        super().__init__(d);l=QHBoxLayout(self);l.setContentsMargins(5,0,2,0);l.setSpacing(1);label=QLabel(d.windowTitle());label.setAttribute(Qt.WA_TransparentForMouseEvents);label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);label.setMinimumWidth(35);d.windowTitleChanged.connect(label.setText);l.addWidget(label,1)
        self.pinbtn=pin_button(d,self);l.addWidget(self.pinbtn);self.floatbtn=QToolButton(self);l.addWidget(self.floatbtn);self.floatbtn.setAutoRaise(True);self.floatbtn.clicked.connect(d.toggle_float);self.closebtn=QToolButton(self);self.closebtn.setText('×');self.closebtn.setAutoRaise(True);self.closebtn.clicked.connect(d.close);l.addWidget(self.closebtn);self.sync(False)
    def sync(self,on):
        self.pinbtn.setVisible(on);self.floatbtn.setText('停靠' if on else '悬浮');self.closebtn.setToolTip('返回原工作区' if on else '隐藏视图，可在视图管理恢复')
    def mousePressEvent(self,e):e.ignore()
    def mouseMoveEvent(self,e):e.ignore()
    def mouseReleaseEvent(self,e):e.ignore()
    def mouseDoubleClickEvent(self,e):e.ignore()


class Dock(QDockWidget):
    def __init__(self,title,host):
        super().__init__(title,host);self.host=host;self._pinned=False;self._last_size=None;self.caption=Caption(self);self.setTitleBarWidget(self.caption);self.topLevelChanged.connect(self.on_float);self.visibilityChanged.connect(self.changed);self.windowTitleChanged.connect(self.changed);self.dockLocationChanged.connect(self.changed)
    def changed(self,*_):
        if isValid(self.host) and hasattr(self.host,'queue_save'):self.host.queue_save()
    def on_float(self,on):
        self.caption.sync(on)
        if not on:self._pinned=False;self._pin_btn.setChecked(False);self._pin_btn.setText('置顶')
        self.changed()
    def toggle_float(self):
        if self.isFloating():return self.redock()
        self.show();self.raise_();self.setFloating(True);self.show()
        if self._last_size:self.resize(self._last_size)
        self.raise_()
    def redock(self):
        if not self.isFloating():return
        self._last_size=self.size()
        if self._pinned:pin(self,False)
        self.setFloating(False);self.show();self.raise_();self.changed()
    def closeEvent(self,event):
        if self.isFloating() and self.host.isVisible() and not getattr(self.host,'_exiting',False):
            event.ignore();self.redock();return
        super().closeEvent(event)


def menu_for(host,menu):
    sub=menu.addMenu('悬浮 / 返回原位');top=menu.addMenu('窗口置顶')
    for dock in [host.device,*host.views.values()]:
        action=sub.addAction(dock.windowTitle());action.setCheckable(True);action.setChecked(dock.isFloating());action.triggered.connect(lambda _=False,d=dock:d.toggle_float())
        a=top.addAction(dock.windowTitle());a.setCheckable(True);a.setChecked(dock._pinned);a.setEnabled(dock.isFloating());a.triggered.connect(lambda _=False,d=dock:d._pin_btn.click())
    menu.addAction('全部返回工作台',lambda:[d.redock() for d in [host.device,*host.views.values()] if d.isFloating()]);menu.addSeparator()
