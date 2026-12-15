from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import QShortcut,QKeySequence
from ui.floating import Caption

class Arrange(QObject):
    def __init__(self,s,m):
        super().__init__(s);self.s=s;self.w=w=s.w;w.setAnimated(False);self.undo_stack=[];self.ghost=None;self.drag=None;self.hint=QLabel(w);self.hint.setAttribute(Qt.WA_TransparentForMouseEvents);self.hint.setStyleSheet('background:rgba(30,122,230,85);border:2px solid #2380de;font-weight:bold;');self.hint.setAlignment(Qt.AlignCenter);self.hint.hide()
        m.addAction('设备管理归左',self.home_device)
        m.addAction('撤销布局  Alt+←',self.undo);self.key=QShortcut(QKeySequence('Alt+Left'),w);self.key.activated.connect(self.undo);m.addAction('恢复已保存位置（保留信号）',lambda:self.restore(self.saved));m.addAction('全部回停',lambda:self.arrange(0));m.addSeparator()
        for i,label in enumerate(['默认上下','波形优先','综合调试','四格分析'],1):m.addAction(label,lambda _,n=i:self.arrange(n))
        m.addSeparator();m.addAction('恢复出厂布局（移除视图）…',w.reset);QApplication.instance().installEventFilter(self)
    def snapshot(self):return set(self.w.views),self.w.saveState(9),self.s.pins()
    def checkpoint(self):self.saved=self.snapshot()
    def remember(self):self.undo_stack=(self.undo_stack+[self.snapshot()])[-15:]
    def restore(self,x):
        if x[0]!=set(self.w.views):return self.w.statusBar().showMessage('视图集合已改变，请使用整理布局')
        self.w.restoreState(x[1],9);self.s.set_pins(x[2]);self.w.queue_save()
    def undo(self):
        if self.undo_stack:self.restore(self.undo_stack.pop())
        else:self.w.statusBar().showMessage('尚无可撤销的布局变更',3000)
    def arrange(self,n):
        self.remember();w=self.w;ds=list(w.views.values())
        for d in [w.device,*ds]:d.redock()
        if not n or not ds:return
        for d in [w.device,*ds]:w.removeDockWidget(d)
        w.addDockWidget(Qt.LeftDockWidgetArea,w.device);w.device.show();ds.sort(key=lambda d:({0:0,1:2,2:1,3:3} if n==2 else {0:0,1:1,2:2,3:3})[d.widget().kind]);w.addDockWidget(Qt.RightDockWidgetArea,ds[0]);ds[0].show()
        slots=[(0,Qt.Vertical)] if n<=2 else [(0,Qt.Vertical),(0,Qt.Horizontal)] if n==3 else [(0,Qt.Vertical),(0,Qt.Horizontal),(1,Qt.Horizontal)]
        if n>=3 and len(ds)>2:ds[1],ds[2]=ds[2],ds[1]
        for i,d in enumerate(ds[1:]):
            if i<len(slots):k,orientation=slots[i];w.splitDockWidget(ds[k],d,orientation)
            else:w.tabifyDockWidget(ds[0],d)
            d.show()
        if n==2 and len(ds)>1:w.resizeDocks(ds[:2],[220,600],Qt.Vertical)
        ds[0].raise_();w.queue_save()

    def home_device(self,right=False,record=True):
        w=self.w;d=w.device
        if record:self.remember()
        width=getattr(self,'device_width',max(260,int(w.width()*.21)))
        d.redock();w.removeDockWidget(d)
        area=Qt.RightDockWidgetArea if right else Qt.LeftDockWidgetArea
        w.addDockWidget(area,d,Qt.Horizontal)
        d.show();d.raise_();w.layout().activate();width=min(width,max(235,w.width()//3));w.resizeDocks([d],[width],Qt.Horizontal);w.queue_save()
        def fit():
            if not d.isFloating() and w.dockWidgetArea(d)==area:w.resizeDocks([d],[width],Qt.Horizontal)
        QTimer.singleShot(65,w,fit)
    def swap(self,a,d):
        w=self.w;x,y=a.objectName(),d.objectName()
        try:a.setObjectName(y);d.setObjectName(x);state=w.saveState(9)
        finally:a.setObjectName(x);d.setObjectName(y)
        w.restoreState(state,9)
    def zone(self,d,q):
        w=self.w;p=w.mapFromGlobal(q);r=w.contentsRect();decks=[a for a in [w.device,*w.views.values()] if not a.isFloating() and a.isVisible() and not a.visibleRegion().isEmpty()]
        if not r.contains(p):return None
        if d is w.device:
            edge=min(max(108,w.width()//5),300);right=p.x()>w.width()-edge
            if p.x()<edge or right:
                top=min([a.y() for a in decks] or [60]);bottom=w.statusBar().geometry().top();width=min(getattr(self,'device_width',265),max(235,w.width()//3))
                return None,6 if right else 5,QRect(w.width()-width if right else 0,top,width,bottom-top)
            return None
        for a in decks:
            if a is w.device:continue
            r=QRect(a.mapTo(w,QPoint()),a.size())
            if not r.contains(p):continue
            if a is d:return a,7,r
            x=(p.x()-r.x())/max(r.width(),1);y=(p.y()-r.y())/max(r.height(),1);ds=[x,1-x,y,1-y];i=ds.index(min(ds)) if min(ds)<.26 else 4
            if i!=4:
                horizontal=i<2;length=r.width() if horizontal else r.height();minimum=lambda x:max(150,x.minimumSizeHint().width(),x.minimumWidth()) if horizontal else max(100,x.minimumSizeHint().height(),x.minimumHeight());lo=minimum(d);hi=length-minimum(a)-6
                if hi<lo:i=4
                else:
                    n=min(hi,max(lo,length//2))
                    if i==0:r.setWidth(n)
                    elif i==1:r.setLeft(r.right()-n+1)
                    elif i==2:r.setHeight(n)
                    else:r.setTop(r.bottom()-n+1)
            return a,i,r
        if not any(a is not w.device for a in decks) and 50<p.y()<w.height()-25:
            x=w.device.width() if w.device in decks and w.device.x()<10 else 0
            return None,8,QRect(x,55,w.width()-x-(w.device.width() if w.device in decks and x==0 else 0),w.height()-85)
        return None
    def begin(self,d,pos):
        self.moved=True;self.before=self.snapshot();self.was_float=d.isFloating();self.original=d.geometry();self.anchor=pos-d.mapToGlobal(QPoint());self.w.autosave.stop();self.w._roomy=None
        if d is self.w.device and not self.was_float and self.w.dockWidgetArea(d)==Qt.LeftDockWidgetArea:self.device_width=d.width()
        if self.was_float:self.alpha=d.windowOpacity();return
        g=self.ghost=QLabel(self.w,Qt.ToolTip|Qt.FramelessWindowHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus|Qt.NoDropShadowWindowHint);g.setAttribute(Qt.WA_TransparentForMouseEvents);g.setAttribute(Qt.WA_ShowWithoutActivating);g.setScaledContents(True);g.setPixmap(d.grab());g.setStyleSheet('border:2px solid #308de9');g.setWindowOpacity(.76)
    def follow(self,d,q):
        w=self.w;target=self.zone(d,q);self.target=target
        if target:
            _,i,r=target;self.hint.setText(['← 左侧分屏','右侧分屏 →','↑ 上方分屏','↓ 下方分屏','合并为标签','设备管理 · 回到左侧','设备管理 · 右侧','保留原位','返回工作区'][i]);self.hint.setGeometry(r);self.hint.show();self.hint.raise_()
        else:self.hint.hide()
        g=self.ghost if self.ghost is not None else d
        screen=QApplication.screenAt(q) or w.screen();area=screen.availableGeometry()
        if self.ghost:
            sz=(d._last_size or self.original.size()).boundedTo(QSize(int(area.width()*.82),int(area.height()*.86)))
            if target:sz.scale(QSize(330,200),Qt.KeepAspectRatio)
            g.resize(sz);g.setWindowOpacity(.55 if target else .82)
        elif getattr(self,'dimmed',False)!=bool(target):
            self.dimmed=bool(target);d.setWindowOpacity(.56 if target else self.alpha)
        ax=round(self.anchor.x()*g.width()/max(1,self.original.width()));ay=min(22,self.anchor.y());g.move(q-QPoint(ax,ay))
        if self.ghost and not g.isVisible():g.show()
    def finish(self,cancel=False):
        d,_=self.drag;self.drag=None;self.hint.hide();g,self.ghost=self.ghost,None
        if g:g.hide();g.deleteLater()
        if not self.moved:return
        w=self.w;w.queue_save()
        if self.was_float and getattr(self,"dimmed",False):d.setWindowOpacity(self.alpha);self.dimmed=False
        if cancel:
            if self.was_float:d.setGeometry(self.original)
            return
        if self.target and self.target[1]==7:return
        self.undo_stack=(self.undo_stack+[self.before])[-15:]
        if self.target:
            a,i,r=self.target
            if d is w.device:self.home_device(i==6,False);return
            if i==8:d.redock();w.addDockWidget(Qt.RightDockWidgetArea,d);d.show();d.raise_();w.queue_save();return
            d.redock();w.removeDockWidget(d);w.addDockWidget(w.dockWidgetArea(a),d);d.show()
            if i==4:w.tabifyDockWidget(a,d)
            else:
                orient=Qt.Horizontal if i<2 else Qt.Vertical;w.splitDockWidget(a,d,orient);w.layout().activate()
                if not i%2:self.swap(a,d);a.show()
                w.resizeDocks([d],[r.width() if i<2 else r.height()],orient)
            d.show();d.raise_()
        else:
            if g:
                rect=g.geometry();d.toggle_float();d.setGeometry(rect)
            w.display.schedule(d,True)
        w.queue_save()
    def eventFilter(self,o,e):
        typ=e.type()
        if typ==QEvent.MouseButtonPress and e.button()==Qt.LeftButton and isinstance(o,Caption) and o.parentWidget() in [self.w.device,*self.w.views.values()]:
            self.drag=(o.parentWidget(),e.globalPosition().toPoint());self.moved=False;self.target=None;return True
        if not self.drag:return False
        d,pos=self.drag
        if typ==QEvent.ApplicationDeactivate or typ==QEvent.KeyPress and e.key()==Qt.Key_Escape:
            self.finish(True);return typ==QEvent.KeyPress
        if typ not in (QEvent.MouseMove,QEvent.MouseButtonRelease):return False
        if typ==QEvent.MouseButtonRelease and e.button()!=Qt.LeftButton:return False
        q=e.globalPosition().toPoint()
        if not self.moved and (q-pos).manhattanLength()>=QApplication.startDragDistance():self.begin(d,pos)
        if self.moved:self.follow(d,q)
        if typ==QEvent.MouseButtonRelease:self.finish()
        return True


