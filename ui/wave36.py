"""Use one old-theme snapshot per visible window, fading its trailing edge."""
from PySide6.QtCore import Qt,QVariantAnimation,QEasingCurve,QRectF,QTimer
from PySide6.QtGui import QPainter,QLinearGradient,QColor,QImage
from PySide6.QtWidgets import QWidget,QApplication,QToolBar,QPushButton,QComboBox,QLabel
from shiboken6 import isValid

class Curtain(QWidget):
    def __init__(self,w):
        image=w.grab()
        super().__init__(w);self.image=image;self.setObjectName('themeCurtain');self.setAttribute(Qt.WA_TransparentForMouseEvents);self.setAttribute(Qt.WA_NoSystemBackground);self.setAttribute(Qt.WA_StyledBackground,False);self.setAutoFillBackground(False);self.setFocusPolicy(Qt.NoFocus);self.setGeometry(w.rect());self.level=0.;self.show();self.raise_()
    def paintEvent(self,e):
        p=QPainter(self)
        try:
            h=self.height();band=max(40,round(h*.28));y=round((h+band)*self.level)-band
            if y+band<h:
                p.save();p.setClipRect(0,max(0,y+band),self.width(),h);p.drawPixmap(0,0,self.image);p.restore()
            start=max(0,y);end=min(h,y+band)
            if end<=start:return
            scale=self.image.devicePixelRatio();im=QImage(self.image.width(),max(1,round((end-start)*scale)),QImage.Format_ARGB32_Premultiplied);im.setDevicePixelRatio(scale);im.fill(Qt.transparent)
            q=QPainter(im);q.drawPixmap(0,-start,self.image);q.setCompositionMode(QPainter.CompositionMode_DestinationIn);g=QLinearGradient(0,y-start,0,y+band-start)
            for x in (0,.15,.35,.5,.65,.85,1):g.setColorAt(x,QColor(0,0,0,round(255*x*x*(3-2*x))))
            q.fillRect(QRectF(0,0,self.width(),end-start),g);q.end();p.drawImage(0,start,im)
        finally:p.end()
    def step(self,x):
        if self.parentWidget().size()!=self.size():self.hide();return
        old=self.level;self.level=x;h=self.height();b=max(40,round(h*.28));a=max(0,int((h+b)*min(old,x))-b-2);self.update(0,a,self.width(),int((h+b)*max(old,x))-a+4)

def end(w):
    old=getattr(w,'curtains',[]);w.curtains=[]
    for c in old:
        if isValid(c):c.hide();c.deleteLater()

def transition(w,dark):
    dark=bool(dark);prev=w.ini.value('dark',False,type=bool)
    if prev==dark and getattr(w,'curtains',None):return
    if hasattr(w,'wave'):w.wave.stop()
    show=hasattr(w,'studio') and w.isVisible() and prev!=dark and w.ini.value('wave36',True,type=bool)
    targets=[v for v in QApplication.topLevelWidgets() if show and v.isVisible() and not v.isMinimized() and w.display.belongs(v)]
    new=[Curtain(v) for v in targets];end(w);w.curtains=new
    w.apply_theme(dark)
    for a in [w.engine,*w.extra]:
        if isValid(a):
            if a.isVisible():a.theme.setCurrentIndex(2 if dark else 1)
            else:a._pending_theme=2 if dark else 1
    if hasattr(w,'flip'):w.flip.setText('☀ 浅色' if dark else '☾ 深色')
    if not new:return
    if not hasattr(w,'wave'):
        ani=w.wave=QVariantAnimation(w);ani.setDuration(530);ani.setStartValue(0.);ani.setEndValue(1.);ani.setEasingCurve(QEasingCurve.InOutSine)
        ani.valueChanged.connect(lambda x:[c.step(x) for c in w.curtains if isValid(c)]);ani.finished.connect(lambda:end(w))
    for c in new:c.raise_()
    w.wave.start()
    def finish():
        if isValid(w) and w.curtains is new and w.wave.state()==QVariantAnimation.Running:w.wave.setCurrentTime(w.wave.duration())
    QTimer.singleShot(575,w,finish)

def equip(w):
    bar=w.findChild(QToolBar,'toolbar');b=w.flip=QPushButton('☀ 浅色' if w.ini.value('dark',False,type=bool) else '☾ 深色');b.clicked.connect(lambda:w.theme(not w.ini.value('dark',False,type=bool)));bar.addWidget(b);a=w.menus[6].addAction('柔和瀑布切换');a.setCheckable(True);a.setChecked(w.ini.value('wave36',True,type=bool));a.toggled.connect(lambda on:w.ini.setValue('wave36',on))
    compact(w,w.engine)

def compact(w,a):
    a.rail.hide();a.channelbar.hide();a.shortcuts[3].setEnabled(False);a.theme.hide();a.theme.setCurrentIndex(2 if w.ini.value('dark',False,type=bool) else 1)
    bar=a.findChild(QToolBar,'toolbar');bar.setContextMenuPolicy(Qt.PreventContextMenu);a.setContextMenuPolicy(Qt.PreventContextMenu)
    for ac in bar.actions():
        x=bar.widgetForAction(ac)
        if isinstance(x,QLabel) or x is a.theme or (isinstance(x,QPushButton) and x.text() in ('示例','专注解析')):ac.setVisible(False)
        if isinstance(x,QPushButton) and x.text()=='标准布局':x.setText('恢复面板')
    first=bar.actions()[0]
    a.initial=a.saveState() if not a.cfg.value('layout') else a.initial
    def add(label,fn):
        b=QPushButton(label);b.clicked.connect(lambda _:fn());bar.insertWidget(first,b)
    add('← 工作台',lambda:(a.hide(),w.showNormal() if w.isMinimized() else w.show(),w.raise_(),w.activateWindow()))
    add('日志分析',a.workspace.reveal);add('手动解析',lambda:(a.pages.setCurrentIndex(0),a.workspace.collapse(),a.right.show()));add('离线曲线',lambda:a.pages.setCurrentIndex(4))
    def page(i):
        a.setWindowTitle(('独立 · ' if a is not w.engine else '')+'BusLens 4.0.0 | '+{0:'离线分析 · 日志 / 位矩阵 / 基线对比',4:'离线曲线',5:'通道状态与统计'}.get(i,'离线分析'))
        a.statusBar().showMessage('Ctrl+F 搜索报文   ·   Ctrl+J 位矩阵   ·   上下键切帧   ·   主题跟随工作台' if i==0 else '返回工作台不会停止正在运行的任务')
    a.pages.currentChanged.connect(page);page(a.pages.currentIndex())
