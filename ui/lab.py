from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QLineEdit,QComboBox,QFileDialog,QCheckBox,QSpinBox
from .widgets import Grid,Trace
from core.codec import decode_message,pack_message
from core.logs import Frame
from core.monitor import Recorder
from pathlib import Path
import can,time

class Lab(QWidget):
    """Offline-only virtual bus. Never creates a hardware interface."""
    def __init__(self,w):
        super().__init__();self.w=w;self.tasks=[];self.record=None;self.plots={};self.play=[]
        self.status=QLabel('仅回放当前日志页 · 不向总线发送');self.loop=QCheckBox('循环');self.speed=QComboBox();self.speed.addItems(['0.5','1','2','5','10']);self.speed.setCurrentIndex(1)
        lay=QVBoxLayout(self)
        from .channels import row
        self.files=[];self.path=None;self.reader=None;self.progress=QLabel('来源：分析页当前记录 · 离线，不向硬件发送');row(lay,('打开日志文件',self.pick_file),('使用当前页',self.use_page),self.progress)
        self.speed.addItem('最快');self.speed.currentIndexChanged.connect(self.adjust)
        row(lay,QLabel('速度 ×'),self.speed,self.loop,('开始回放',self.replay),('暂停 / 继续',self.pause_play),('停止',self.stop),w.paused)
        self.step=QSpinBox();self.step.setRange(1,10000);self.only=QLineEdit();self.only.setPlaceholderText('仅回放 HEX ID，逗号分隔；留空全部');self.chan=QSpinBox();self.chan.setRange(0,255);self.chan.setSpecialValueText('保留原通道');self.stepping=False;row(lay,self.only,QLabel('虚拟通道'),self.chan,QLabel('步长'),self.step,('单步 / N 帧',self.advance))
        lay.addWidget(w.stream);self.recbtn=QPushButton('保存回放流为 BLF');self.recbtn.clicked.connect(self.record_dialog);row(lay,self.recbtn,self.status)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(20);self.held=None
        self.graph=QWidget();self.graphs=QVBoxLayout(self.graph);self.graphs.addWidget(QLabel('最近 200 个样本 · 各信号独立纵轴 · 从解析页添加'))
    def stop(self):
        if self.reader:self.reader.close();self.reader=None
        self.play=[];self.status.setText('回放已停止')
    def reset(self):self.stop();self.clear_plots()
    def clear_plots(self):
        for _,(label,plot) in self.plots.items():label.deleteLater();plot.deleteLater()
        self.plots.clear()
    def watch(self):
        if not self.w.rows:return
        s,_,x=self.w.rows[self.w.sel];key=self.w.current,s['name']
        if key not in self.plots:
            if len(self.plots)>=4:return self.w.error('最多四路，请先清空曲线')
            label=QLabel(f"{hex(key[0][0])} · {key[1]} · {s['unit']}");plot=Trace();plot.samples=[x];self.plots[key]=label,plot;self.graphs.addWidget(label);self.graphs.addWidget(plot)
        self.w.pages.setCurrentWidget(self.graph)
    def feed(self,a):
        self.w.monitor.feed(a)
        if hasattr(self,'sink'):self.sink(a)
        if self.record and not self.record.submit(a):self.status.setText('录制过载，数据不完整')
        key=a.aid,a.ext
        if key not in self.w.db or len(a.data)!=self.w.db[key]['dlc']:return
        for s,_,v in decode_message(a.data,self.w.db[key]):
            pair=self.plots.get((key,s['name']))
            if pair:
                plot=pair[1];plot.samples=(plot.samples+[v])[-200:]
                if not self.w.paused.isChecked():plot.update()
    def pick_file(self):
        names=QFileDialog.getOpenFileNames(self,'按选择顺序离线回放','','CAN (*.trc *.asc *.blf)')[0]
        if names:self.stop();self.files=list(map(Path,names));self.path=self.files[0];self.progress.setText(f'{len(names)} 个文件 · '+self.path.name);self.progress.setToolTip('\n'.join(names))
    def use_page(self):self.stop();self.files=[];self.path=None;self.progress.setText('来源：分析页当前记录 · 离线')
    def adjust(self):
        new=float(self.speed.currentText()) if self.speed.currentText()!='最快' else 0
        if self.play:
            now=self.held or time.monotonic();self.origin=now-(now-self.origin)*self.factor/new if new and self.factor else now
            if not self.factor:self.first=self.play[self.pos].ts
        self.factor=new
    def playlist(self):
        from core.logs import read
        from dataclasses import replace
        last=None
        for i,path in enumerate(self.files or [self.path]):
            self.progress.setText(f'{i+1}/{len(self.files) or 1} · {Path(path).name}');offset=None
            for f in read(path,self.events):
                if offset is None:offset=0 if last is None else last+0.001-f.ts
                last=f.ts+offset;yield replace(f,ts=last)
    def replay(self):
        from core.logs import read
        self.stop()
        try:self.ids={int(x.strip(),16) for x in self.only.text().split(',') if x.strip()}
        except ValueError:self.status.setText('无效的十六进制 ID');return
        self.stop();self.events=[];self.pos=0;self.held=None;self.adjust()
        try:
            if self.path:
                self.reader=self.playlist();self.play=[next(self.reader)]
            else:self.play=list(self.w.frames)
            if not self.play:raise ValueError('无数据')
            self.origin=time.monotonic();self.first=self.play[0].ts;self.played=0
        except Exception as exc:self.stop();self.status.setText('无法回放：'+(str(exc) or '无数据'))
    def pause_play(self):
        if not self.play:return
        if self.held is None:self.held=time.monotonic()
        else:self.origin+=time.monotonic()-self.held;self.held=None
    def advance(self):
        if not self.play:self.replay()
        if not self.play:return
        self.held=None;self.stepping=True;self.tick();self.stepping=False
        if self.play:self.first=self.play[self.pos].ts;self.held=self.origin=time.monotonic()
    def tick(self):
        now=time.monotonic()
        if not self.play or self.held is not None:return
        for _ in range(self.step.value() if self.stepping else 100):
            a=self.play[self.pos]
            if not self.stepping and self.factor and a.ts-self.first>(now-self.origin)*self.factor:break
            if not self.ids or a.aid in self.ids:
                from dataclasses import replace
                self.feed(replace(a,channel=self.chan.value()-1) if self.chan.value() else a);self.played+=1
            self.pos+=1;self.status.setText(f'离线回放 {self.played} 帧 · ST {len(self.events)}')
            if self.reader:
                try:self.play[0]=next(self.reader);self.pos=0
                except StopIteration:pass
                except Exception as exc:self.stop();self.status.setText(str(exc));return
            if self.pos==len(self.play):
                if self.loop.isChecked():self.replay()
                else:
                    self.stop();self.status.setText(f'完成 {self.played} 帧 · ST {len(self.events)}')
                break
    def record_dialog(self):
        if self.record:self.finish();return
        name=QFileDialog.getSaveFileName(self,'仅新建文件',str(self.w.root),'BLF (*.blf)')[0]
        if name:
            try:self.begin(Path(name))
            except Exception as e:self.w.error(str(e))
    def begin(self,path):
        self.writer=can.BLFWriter(path.open('xb'));self.record=Recorder(lambda f:self.writer.on_message_received(f.message()));self.recbtn.setText('停止录制')
    def finish(self):
        r=self.record
        if not r:return
        self.record=None;self.recbtn.setText('保存回放流为 BLF')
        try:
            try:r.close()
            finally:self.writer.stop()
            self.status.setText(f'已写入 {r.written} 帧')
        except Exception as exc:self.w.error(str(exc))
