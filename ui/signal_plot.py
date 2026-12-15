"""Time domain plot: timestamps, independent y axes and bucket extrema."""
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QPainter,QPen,QColor,QPainterPath
from PySide6.QtWidgets import QWidget
from core.precision import text
from fractions import Fraction
from collections import OrderedDict
import math


def envelope(points,start,seconds,width):
    if len(points)<2*width:return points
    out=[];chunk=[];last=None
    def flush():
        if not chunk:return
        lo=min(range(len(chunk)),key=lambda i:chunk[i][1]);hi=max(range(len(chunk)),key=lambda i:chunk[i][1])
        out.extend(chunk[i] for i in sorted({0,lo,hi,len(chunk)-1}))
    for t,x in points:
        j=int((t-start)*width/seconds)
        if j!=last:flush();chunk=[];last=j
        chunk.append((t,x))
    flush();return out


class BaseChart(QWidget):
    def __init__(self,panel):
        super().__init__();self.panel=panel;self.setMouseTracking(True);self.reset();self.setMinimumWidth(140);self.setMinimumHeight(140);self.setToolTip('左键放置 A，Shift + 左键放置 B，双击空白添加信号；量程独立，横轴为数据源时间')
    def reset(self):self.lines=[];self.cursors=[None,None];self.start=0.;self.end=0.;self.seconds=10.;self.update()
    def readout(self):
        out=[]
        for group in self.lines:
            for t in group:
                vals=[]
                for p,x in zip('AB',self.cursors):
                    if x is None:continue
                    value=next((v for stamp,v in reversed(t.points) if stamp<=x),None);vals.append(p+': '+(text(value) if value is not None else '—'))
                if vals:out.append(t.b.name+' '+', '.join(vals))
                if len(out)>=10:return '   '.join(out)
        return '   '.join(out)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton and self.lines:
            i=int(bool(e.modifiers() & Qt.ShiftModifier));self.cursors[i]=self.start+self.seconds*max(0,min(1,(e.position().x()-14)/max(1,self.width()-28)));self.update();self.panel.cursor_text()
        super().mousePressEvent(e)
    def wheelEvent(self,e):
        if e.modifiers() & Qt.ShiftModifier:
            self.panel.span.setValue(max(1,round(self.seconds*(0.5 if e.angleDelta().y()>0 else 2))));e.accept()
        else:super().wheelEvent(e)
    def paintEvent(self,e):
        p=QPainter(self)
        try:self.draw(p,e.rect())
        finally:p.end()
    def draw(self,p,region):
        dark=self.panel.host.ini.value('dark',False,type=bool);p.fillRect(self.rect(),QColor('#122031' if dark else '#fbfdff'));fg=QColor('#dae8fb' if dark else '#38536c');p.setPen(fg)
        if not self.lines:
            p.drawText(self.rect(),Qt.AlignCenter,'右键或双击添加信号\n也可从 DBC 视图拖入');return

from PySide6.QtWidgets import QToolTip,QRubberBand,QDialog,QVBoxLayout,QPushButton
from PySide6.QtCore import QRect,QPoint
import time

class Chart(BaseChart):
    def __init__(self,panel):
        super().__init__(panel);self.gesture=None;self.highlight=False;self.rubber=QRubberBand(QRubberBand.Rectangle,self);self.setMinimumWidth(345);self.setToolTip('点击选中，Ctrl/Shift 多选，双击详情；滚轮缩放，拖框冻结放大，双击空白复位；瀑布右拖改变倾斜，中键滚动')
    def reset(self):
        super().reset();self.zoom=None;self.hit=[];self.limits={};self.angle=28;self.depth=36;self.origin=75;self.width_time=250
    def sync(self,items):
        mode=self.panel.mode.currentIndex();self.mode=mode;groups=OrderedDict();chosen=set(self.panel.selected())
        if self.highlight and chosen:items=[t for t in items if t.b.key in chosen]
        for i,t in enumerate(items):groups.setdefault([0,t.b.group,t.b.key,i//12,t.b.unit][mode],[]).append(t)
        self.lines=list(groups.values());self.seconds=self.panel.span.value();self.end=max((t.points[-1][0] for t in items if t.points),default=0.);self.start=self.end-self.seconds
        if self.zoom:self.start,self.end=self.zoom;self.seconds=max(1e-9,self.end-self.start)
        h=max(520,self.fontMetrics().height()*21) if mode==3 else 180;self.setMinimumHeight(h*len(groups)+30 if len(groups)>1 else max(250,len(items)*self.fontMetrics().height()*2+45) if mode==3 else 155);self.update()
    def bounds(self,key,vals,fixed=None):
        if fixed:return tuple(map(Fraction,fixed))
        a=Fraction(min(vals));b=Fraction(max(vals));pad=(b-a)/14 if b>a else max(abs(a)/100,Fraction(1,1000));now=time.monotonic();old=self.limits.get(key)
        if old and old[0]<=a<=b<=old[1] and (now-old[2]<2 or (b-a)*2>old[1]-old[0]):return old[:2]
        step=(b-a)/4 if b>a else pad/2
        mag=Fraction(10)**(len(str(step.numerator))-len(str(step.denominator)))
        if mag>step:mag/=10
        step=next(mag*x for x in [1,2,Fraction(5,2),5,10] if mag*x>=step)
        lower=(a//step)*step if b>a else a-2*step
        upper=-((-b)//step)*step if b>a else b+2*step
        if upper-lower<4*step:lower-=((4*step-(upper-lower))//(2*step))*step
        upper=max(upper,lower+4*step)
        self.limits[key]=(lower,upper,now);return lower,upper
    def draw(self,p,region):
        self.hit=[]
        if not self.lines:return super().draw(p,region)
        dark=self.panel.host.ini.value('dark',False,type=bool);p.fillRect(self.rect(),QColor('#122031' if dark else '#fbfdff'));fg=QColor('#d4e5fa' if dark else '#293f56');grid=QColor('#344961' if dark else '#d6e2ef');fm=p.fontMetrics();font=fm.height();h=(self.height()-30)/len(self.lines);water=self.mode==3;selected=set(self.panel.selected());p.setRenderHint(QPainter.Antialiasing,True)
        for j,group in enumerate(self.lines):
            if (j+1)*h<self.visibleRegion().boundingRect().top() or j*h>self.visibleRegion().boundingRect().bottom():continue
            top=j*h+font+12;bottom=(j+1)*h-12;left=min(self.width()//3,200) if water else max(72,fm.horizontalAdvance('-0.0000123')+11);right=self.width()-left if self.mode in (0,1) else self.width()-15
            data={t.b.key:[v for v in t.points if self.start<=v[0]<=self.end] for t in group};axes=sorted([t for t in group if data[t.b.key]],key=lambda t:t.b.key not in selected)[:2];common=None
            if self.mode==4:
                allvals=[x for vs in data.values() for _,x in vs]
                if allvals:common=self.bounds(('shared',group[0].b.unit),allvals)
            n=len(group);dz=min(self.depth,(bottom-top)*.69/max(n-1,1)) if water else 0;dx=min(self.angle,(right-left)*.39/max(n-1,1)) if water else 0;gw=max(12,right-left-dx*(n-1));gh=max(12,bottom-top-dz*(n-1));legend=[]
            for i in reversed(range(n)):
                t=group[i];b=t.b;vals=data[b.key];x0=left+i*dx;y0=bottom-dz*i;col=QColor(b.color);active=b.key in selected
                if water or i==n-1:
                    p.setPen(QPen(grid,1))
                    for k in range(11):
                        x=x0+gw*k/10;p.drawLine(QPointF(x,y0),QPointF(x,y0-gh))
                        if water and i:p.drawLine(QPointF(x,y0),QPointF(x-dx,y0+dz))
                    for k in range(5):p.drawLine(QPointF(x0,y0-gh*k/4),QPointF(x0+gw,y0-gh*k/4))
                if water:
                    p.setPen(col);p.drawLine(QPointF(left-6,y0),QPointF(x0,y0));p.drawText(QRectF(0,y0-font,left-7,font+4),Qt.AlignRight|Qt.AlignVCenter,f'{i+1} · {fm.elidedText(b.name,Qt.ElideLeft,int(left-43))}')
                if not vals:continue
                lo,hi=common or self.bounds(b.key,[v for _,v in vals],b.limits);scale=hi-lo or Fraction(1)
                if not water and t in axes and (not common or t is axes[0]):
                    side=t is axes[0];x=0 if side else right+4;p.setPen(col if not common else fg);ticks=4 if gh>=font*5 else 2
                    for k in range(ticks+1):
                        val=lo+scale*k/ticks;p.drawText(QRectF(x,y0-gh*k/ticks-font/2,left-6,font),Qt.AlignVCenter|(Qt.AlignRight if side else Qt.AlignLeft),f'{float(val):.6g}')
                    legend.insert(0,('左 ' if side else '右 ')+b.name+' '+b.unit)
                path=QPainterPath();last=None
                for stamp,v in envelope(vals,self.start,self.seconds,int(gw)):
                    x=x0+gw*(stamp-self.start)/self.seconds;y=y0-gh*max(0.,min(1.,float((Fraction(v)-lo)/scale)))
                    if last is None:path.moveTo(x,y)
                    else:path.lineTo(x,last);path.lineTo(x,y)
                    last=y
                if selected and not active:col.setAlpha(105)
                p.setPen(QPen(col,b.width+(1.6 if active else 0)));p.drawPath(path);p.drawEllipse(QPointF(x,y),2,2);self.hit.append((t,path,x0,gw,y0,vals))
                for name,v in zip('AB',self.cursors):
                    if v is not None and self.start<=v<=self.end and (water or not i):
                        cx=x0+gw*(v-self.start)/self.seconds;p.setPen(QPen(QColor('#e66a29'),1.3,Qt.DashLine));p.drawLine(QPointF(cx,y0),QPointF(cx,y0-gh));p.drawText(int(cx+2),int(y0-gh+font),name)
            p.setPen(fg);title=f'瀑布 · 独立幅度 · {j*12+1}–{j*12+n}  |  Ctrl 多选 · 双击详情' if water else ('同单位共轴 · '+group[0].b.unit if common else '   '.join(legend) or '暂无采样')
            if self.mode==1:title=group[0].b.group+' · '+title
            if len(group)>2 and self.mode in (0,1):title+=' · 其余独立量程，点选切轴'
            if self.zoom:title='局部冻结 · '+title
            p.drawText(8,int(top-10),fm.elidedText(title,Qt.ElideRight,self.width()-15))
            self.origin=left;self.width_time=gw
        for i in range(5):
            x=self.origin+self.width_time*i/4;p.setPen(fg);p.drawText(QRectF(x-37,self.height()-29,74,26),Qt.AlignCenter,f'{(i/4-1)*self.seconds:.4g}s')
    def near(self,q):
        from bisect import bisect_right
        for t,path,x0,gw,y0,vals in reversed(self.hit):
            if q.x()<x0-6 or q.x()>x0+gw+6:continue
            stamp=self.start+self.seconds*(q.x()-x0)/gw;n=max(0,bisect_right(vals,(stamp,math.inf))-1)
            from PySide6.QtGui import QPainterPathStroker
            pen=QPainterPathStroker();pen.setWidth(10)
            if pen.createStroke(path).contains(q) or (q-path.currentPosition()).manhattanLength()<8:return t,vals[n],x0,gw
    def mousePressEvent(self,e):
        if not self.lines:return QWidget.mousePressEvent(self,e)
        self.gesture=e.position(),e.button(),self.angle,self.depth;e.accept()
    def mouseMoveEvent(self,e):
        q=e.position()
        if self.gesture:
            start,button,a,z=self.gesture;dv=q-start
            if button==Qt.LeftButton and dv.manhattanLength()>8:self.rubber.setGeometry(QRect(start.toPoint(),q.toPoint()).normalized());self.rubber.show()
            elif button==Qt.RightButton and self.mode==3:self.angle=max(0,min(110,a+dv.x()/3));self.depth=max(4,min(150,z-dv.y()/3));self.update()
            elif button==Qt.MiddleButton:
                area=self.parent().parent();area.verticalScrollBar().setValue(area.verticalScrollBar().value()-int(dv.y()));self.gesture=q,button,a,z
            return
        hit=self.near(q)
        if hit:
            t,(stamp,v),_,_=hit;QToolTip.showText(e.globalPosition().toPoint(),f'{t.b.name} · {t.b.src}\n{stamp:.6f} s   {text(v)} {t.b.unit}',self)
        else:QToolTip.hideText()
    def mouseReleaseEvent(self,e):
        g,self.gesture=self.gesture,None;self.rubber.hide()
        if not g or g[1]!=Qt.LeftButton or not self.lines:return
        q=e.position();hit=self.near(q);x0,w=hit[2:] if hit else (self.origin,self.width_time);stamp=lambda x:self.start+self.seconds*max(0,min(1,(x-x0)/max(w,1)))
        if abs(q.x()-g[0].x())>10:
            a,b=sorted((stamp(g[0].x()),stamp(q.x())))
            if b-a>.000001:
                if not self.panel.pause.isChecked():self.panel.pause.click()
                self.zoom=a,b;self.panel.redraw()
            return
        if hit:
            t=hit[0];grid=self.panel.grid;row=self.panel.rows[t.b.key];old=grid.currentItem();ctrl=e.modifiers()&Qt.ControlModifier;shift=e.modifiers()&Qt.ShiftModifier
            if shift and old:
                i,j=sorted((grid.indexOfTopLevelItem(old),grid.indexOfTopLevelItem(row)))
                for n in range(i,j+1):grid.topLevelItem(n).setSelected(True)
            elif ctrl:row.setSelected(not row.isSelected())
            else:grid.clearSelection();grid.setCurrentItem(row);row.setSelected(True)
            grid.scrollToItem(row)
        self.cursors[int(bool(e.modifiers()&Qt.ShiftModifier))]=stamp(q.x());self.update();self.panel.cursor_text()
    def mouseDoubleClickEvent(self,e):
        self.gesture=None;hit=self.near(e.position())
        if hit:self.detail([hit[0].b.key])
        elif self.lines:self.fit()
        else:self.panel.choose()
    def fit(self):
        self.zoom=None;self.highlight=False;self.limits.clear();self.angle=28;self.depth=36;self.panel.redraw()
    def wheelEvent(self,e):
        if len(self.lines)>1 and not e.modifiers()&Qt.ControlModifier:return QWidget.wheelEvent(self,e)
        self.zoom=None;self.panel.span.setValue(max(1,round(self.seconds*(.5 if e.angleDelta().y()>0 else 2))));e.accept()
    def detail(self,keys=None):
        keys=keys or self.panel.selected()
        if not keys:return self.panel.host.statusBar().showMessage('请在左侧或曲线中选择一个或多个信号',3000)
        from ui.watch import Watch
        from ui.floating import tool_pin
        from dataclasses import replace
        d=QDialog(self.panel,Qt.Window);d.setAttribute(Qt.WA_DeleteOnClose);d.setWindowTitle('信号详情 · '+str(len(keys))+' 路');d.resize(1130,650);l=QVBoxLayout(d);v=Watch(self.panel.host,2,{'style':2,'span':self.panel.span.value(),'bindings':[replace(self.panel.cap.items[k].b,enabled=True).dump() for k in keys]});l.addWidget(v);v._ready=False
        for k,t in v.cap.items.items():
            src=self.panel.frozen.get(k,self.panel.cap.items[k]);t.points.extend(src.points);t.value=src.value;t.stamp=src.stamp;t.count=src.count;t.last=src.last;t.status=src.status;t.frame=src.frame;t.sample_session=getattr(src,"sample_session",None)
        if self.panel.pause.isChecked():v.pause.click()
        v.chart.zoom=self.zoom;v.redraw();b=QPushButton('区间统计 · 最小 / 最大 / 均值 / 峰峰值');b.clicked.connect(v.statistics);l.addWidget(b);tool_pin(d);d.show();return d
