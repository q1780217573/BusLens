from core.presets import PRESETS, NOMINAL, DATA, preset, describe
from PySide6.QtCore import QSignalBlocker
from core.precision import raw_display,text
from dataclasses import asdict
import json
from pathlib import Path
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QPushButton,QFileDialog,QMessageBox,QTabWidget)
from core.channels import Profile,Session,available
from core.monitor import Monitor,Recorder
import can
from core.dbc import parse_dbc
from core.codec import decode_message
from .widgets import Grid


def row(layout,*items):
    h=QHBoxLayout();layout.addLayout(h)
    for item in items:
        if isinstance(item,tuple):
            b=QPushButton(item[0]);b.clicked.connect(item[1]);h.addWidget(b)
        else:h.addWidget(item)

class Config(QDialog):
    def __init__(self,w,owner):
        super().__init__(w);self.setWindowTitle('BusLens    /    CAN 通道配置');self.resize(910,615);v=QVBoxLayout(self);v.setSpacing(13)
        self.owner=owner;self.channel=QComboBox();self.channel.setMinimumWidth(340);self.state=QLabel('');self.state.setWordWrap(True);self.state.setTextFormat(Qt.PlainText)
        row(v,QLabel('硬件通道'),self.channel,('刷新设备',self.scan));v.addWidget(self.state)
        p=Profile();self.p=p;self.alias=QLineEdit(p.alias);self.alias.setPlaceholderText('工位别名，例如 CANFD1-右');self.mode=QComboBox();self.mode.addItems(['只监听','正常收发 · 参与 ACK']);self.mode.setCurrentIndex(int(not p.passive));self.fd=QCheckBox('CAN FD');self.fd.setChecked(p.fd)
        self.clock=QComboBox();self.clock.addItems(['80','60','40','30','24','20']);self.clock.setCurrentText(str(p.clock//1000000))
        title=QLabel('别名');title.setObjectName('heading');row(v,title,self.alias);row(v,self.mode,self.fd,QLabel('FD 时钟 MHz'),self.clock)
        self.loading=True;self.combo=QComboBox();self.combo.addItem('自定义 / 已保存的通道参数')
        for title,*_ in PRESETS:self.combo.addItem(title)
        self.rates=[]
        for title,items in [('仲裁速率 ▼',NOMINAL),('数据速率 ▼',DATA)]:
            pick=QComboBox();pick.addItem(title,None)
            for rate,name in items:pick.addItem(name,rate)
            self.rates.append(pick)
        row(v,QLabel('位时序预设'),self.combo,*self.rates)
        grid=QGridLayout();v.addLayout(grid);self.values=[]
        for col,t in enumerate(['阶段','bit/s','采样 %','SJW','手动','BRP','SEG1','SEG2']):grid.addWidget(QLabel(t),0,col)
        for j,(label,vals) in enumerate([('仲裁',p.nominal),('数据',p.data)],1):
            grid.addWidget(QLabel(label),j,0);cells=[]
            for i,x in enumerate(vals):
                if i==3:cell=QCheckBox();cell.setChecked(x);cell.toggled.connect(self.calc)
                else:
                    cell=QDoubleSpinBox() if i==1 else QSpinBox();cell.setRange(1,[12000000,99.99,128,1,1024,256,128][i]);cell.setValue(x);cell.valueChanged.connect(self.calc)
                grid.addWidget(cell,j,i+1);cells.append(cell)
            self.values.append(cells)
        self.summary=QLabel();self.summary.setWordWrap(True);self.summary.setMinimumHeight(64);v.addWidget(self.summary)
        self.dbc=QLineEdit(p.dbc);self.dbc.setPlaceholderText('留空跟随主界面 DBC');row(v,QLabel('通道 DBC'),self.dbc,('浏览',self.pick),('跟随主界面',self.dbc.clear))
        v.addWidget(QLabel('手动模式以实际速率为准。保存不会连接；连接前再次确认。'))
        self.ok=QPushButton('保存配置');self.ok.setObjectName('primary');self.ok.clicked.connect(lambda:self.save(False));self.connect_btn=QPushButton('保存并连接…');self.connect_btn.clicked.connect(lambda:self.save(True));self.do_connect=False;row(v,('取消',self.reject),self.ok,self.connect_btn)
        self.combo.activated.connect(self.apply_preset)
        for i,c in enumerate(self.rates):c.activated.connect(lambda idx,j=i:self.rate(j,idx))
        self.loading=False
        self.fd.toggled.connect(self.switch);self.clock.currentIndexChanged.connect(self.calc);self.channel.currentIndexChanged.connect(self.restore);self.scan()
    def apply_preset(self,idx):
        if not idx:return
        p=preset(self.profile(),idx-1);self.apply_values(p);self.combo.setCurrentIndex(idx)
    def rate(self,j,i):
        value=self.rates[j].itemData(i)
        if not value:return
        self.loading=True;self.values[j][3].setChecked(False);self.values[j][0].setValue(value);self.loading=False;self.combo.setCurrentIndex(0);self.calc()
    def apply_values(self,p):
        self.loading=True;self.fd.setChecked(p.fd);self.clock.setCurrentText(str(p.clock//1000000))
        for cells,values in zip(self.values,[p.nominal,p.data]):
            for i,(c,v) in enumerate(zip(cells,values)):
                if i==3:c.setChecked(v)
                else:c.setValue(v)
        self.loading=False;self.calc()
    def scan(self):
        old=self.channel.currentData() or getattr(self.owner,'preferred',None) or self.owner.choose.currentText();self.channel.blockSignals(True);self.channel.clear()
        try:
            self.owner.scan();self.state.setText('未检测到 PCAN 设备。请检查插卡与 PEAK 驱动，或刷新。')
            for k,(state,fd) in self.owner.info.items():
                tag='已连接' if k in self.owner.sessions else {1:'空闲',2:'其他客户端占用',3:'PCAN-View 占用'}.get(state,'不可用')
                self.channel.addItem(f"{k}   ·   {'FD' if fd else 'CAN'}   ·   {tag}",k)
        except Exception as e:self.state.setText('设备枚举失败，请检查 PEAK x64 驱动：'+str(e))
        if not self.channel.count():self.channel.setPlaceholderText('没有可用设备')
        self.channel.setCurrentIndex(self.channel.findData(old) if old else (0 if self.channel.count() else -1));self.channel.blockSignals(False);self.restore()
    def restore(self,*_):
        k=self.channel.currentData();p=self.owner.profiles.get(k,Profile(k or ''));self.p=p
        if k:self.state.setText('预设只改时序，不改通道、监听模式及 DBC。带 ★ 的配置对应 80 MHz、500 k / 2 M。')
        elif self.channel.count():self.state.setText('原通道已不在枚举列表，请手动重新选择。')
        self.alias.setText(p.alias);self.mode.setCurrentIndex(int(not p.passive));self.dbc.setText(p.dbc);self.combo.setCurrentIndex(0);self.apply_values(p)
        if k:
            for idx in range(len(PRESETS)):
                ref=preset(p,idx)
                if (ref.fd,ref.clock,ref.nominal,ref.data)==(p.fd,p.clock,tuple(p.nominal),tuple(p.data)):self.combo.setCurrentIndex(idx+1);break
    def switch(self,on):
        if self.loading:return
        if not on and self.values[0][3].isChecked():
            self.loading=True;self.values[0][3].setChecked(False);self.loading=False
        if not self.values[0][3].isChecked():self.values[0][1].setValue(80 if on else 87.5)
        self.calc()
    def pick(self):
        name=QFileDialog.getOpenFileName(self,'独立 DBC',str(self.parent().root),'DBC (*.dbc)')[0]
        if name:self.dbc.setText(name)
    def profile(self):
        values=[tuple(c.isChecked() if i==3 else c.value() for i,c in enumerate(cells)) for cells in self.values]
        return Profile(self.p.channel,self.alias.text().strip(),self.fd.isChecked(),not self.mode.currentIndex(),int(self.clock.currentText())*1000000,*values,self.dbc.text().strip())
    def calc(self,*_):
        if self.loading:return
        self.combo.setCurrentIndex(0);self.connect_btn.setEnabled(False);self.ok.setEnabled(False)
        self.clock.setEnabled(self.fd.isChecked());self.rates[1].setEnabled(self.fd.isChecked())
        for j,cells in enumerate(self.values):
            manual=cells[3].isChecked()
            for i,c in enumerate(cells):c.setEnabled((not j or self.fd.isChecked()) and (i in (2,3) or (i>3)==manual))
        try:
            p=self.profile();_,parts=p.timing();self.summary.setText(describe(p));self.summary.setTextFormat(Qt.PlainText)
            for j,cells in enumerate(self.values):
                if j>=len(parts):self.rates[j].setCurrentIndex(0);continue
                t=parts[j];self.rates[j].setCurrentIndex(max(0,self.rates[j].findData(t['actual_bitrate'])))
                for i,key in [(0,'actual_bitrate'),(1,'actual_sp')] if cells[3].isChecked() else [(4,'brp'),(5,'tseg1'),(6,'tseg2')]:
                    with QSignalBlocker(cells[i]):cells[i].setValue(t[key])
            k=self.channel.currentData()
            if not k:return
            availability,fd=self.owner.info[k]
            if k in self.owner.sessions or availability!=1:self.summary.setText(self.summary.text()+'\n通道已连接或被占用，未接管。');return
            if self.fd.isChecked() and not fd:self.summary.setText(self.summary.text()+'\n该设备不支持 FD。');return
            self.ok.setEnabled(True);self.connect_btn.setEnabled(True)
        except Exception as exc:self.summary.setText(str(exc))
    def save(self,connect=False):
        if not self.ok.isEnabled() or (connect and not self.connect_btn.isEnabled()):return
        self.do_connect=connect
        try:
            p=self.profile();p.timing()
            if p.dbc:parse_dbc(p.dbc)
        except Exception as exc:QMessageBox.warning(self,'配置无效',str(exc));return
        self.p=p;self.accept()

class Channels(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.sessions={};self.profiles={};self.info={};self.monitor=Monitor();self.live={};self.recent=[];self.sources={};self.serial=0;self.selected=None
        try:
            for data in json.loads(w.cfg.value('profiles','[]')):
                p=Profile(**data);p.timing();self.profiles[p.channel]=p
        except Exception:w.statusBar().showMessage('存储的通道参数无法读取，请重新配置')
        self.choose=QComboBox();self.choose.setMinimumWidth(168);self.summary=QLabel();self.count=QLabel();self.button=QPushButton();self.button.setObjectName('primary');self.button.clicked.connect(self.toggle);self.choose.currentIndexChanged.connect(self.sync)
        self.lock=QCheckBox('冻结显示');self.filter=QComboBox();self.filter.addItem('全部通道',None);self.filter.currentIndexChanged.connect(lambda:self.refresh(True))
        self.states=Grid('物理通道 别名 帧类型 模式 状态 接收 队列丢弃 DBC');self.states.setMaximumHeight(150);self.states.setColumnWidth(4,200);self.states.clicked.connect(lambda ix:self.choose.setCurrentText(list(self.sessions)[ix.row()]))
        self.agg=Grid('通道 ID 方向 计数 变化 周期ms 数据');self.trace=Grid('通道 时间戳 ID 帧型 方向 数据');self.preview=Grid('信号 Raw 物理值 单位 枚举');self.detail=QLabel('选择报文查看通道独立 DBC 信号');self.detail.setTextFormat(Qt.PlainText)
        self.agg.clicked.connect(lambda ix:self.select(self.keys[ix.row()]));self.trace.clicked.connect(lambda ix:self.show_snapshot(self.recent[ix.row()]))
        views=QTabWidget();views.addTab(self.agg,'聚合视图');views.addTab(self.trace,'逐帧 · 最近 800');views.currentChanged.connect(lambda:self.refresh(True))
        self.record=None;self.writer=None;self.recbtn=QPushButton('录制 BLF…');self.recbtn.clicked.connect(self.record_dialog)
        lay=QVBoxLayout(self);row(lay,self.filter,self.lock,self.recbtn,('断开全部',self.stop_all));lay.addWidget(self.states);lay.addWidget(views,3);lay.addWidget(self.detail);lay.addWidget(self.preview,2)
        self.populate();self.timer=QTimer(self);self.timer.timeout.connect(self.pump);self.timer.start(80)
    def record_dialog(self):
        if self.record:self.finish_record();return
        if not any(s.ready for s in self.sessions.values()):return self.w.error('请先连接设备')
        path=QFileDialog.getSaveFileName(self,'录制全部通道到新文件','','BLF (*.blf)')[0]
        if path:
            try:self.begin_record(Path(path))
            except Exception as exc:self.w.error(str(exc))
    def begin_record(self,path):
        from core.volumes import Volumes
        self.writer=Volumes(path,*getattr(self,'split_record',(0,0)));self.record=Recorder(lambda f:self.writer.on_message_received(f.message()));self.recbtn.setText('停止录制')
        self.startlost={s.index:s.lost+getattr(s,'driver_overruns',0) for s in self.sessions.values()};self.recordlost=0
    def finish_record(self):
        r=self.record
        if not r:return
        self.record=None;self.recbtn.setText('录制 BLF…')
        try:
            try:r.close()
            finally:self.writer.stop()
            lost=self.recordlost+sum(s.lost+getattr(s,'driver_overruns',0)-self.startlost.get(s.index,0) for s in self.sessions.values())
            if lost:raise RuntimeError(f'记录可能不完整，接收丢弃或驱动溢出 {lost} 次')
            self.w.statusBar().showMessage(f'录制结束 · 写入 {r.written} 帧 · {len(self.writer.paths)} 卷')
        except Exception as exc:self.w.error(str(exc))
    def populate(self,preferred=None):
        old=preferred or self.choose.currentText();self.choose.blockSignals(True);self.choose.clear();self.choose.addItems(list(self.sessions));self.choose.setCurrentText(old);self.choose.blockSignals(False);self.sync()
    def scan(self):
        self.info={};self.info={k:(state,fd) for k,state,fd in available() if k!='PCAN_NONEBUS'}
    def sync(self,*_):
        s=self.sessions.get(self.choose.currentText());self.choose.setVisible(bool(self.sessions));self.button.setVisible(bool(s));self.button.setText('断开所选')
        self.summary.setText(('CAN FD' if s.p.fd else 'CAN')+(' · 监听' if s.p.passive else ' · 正常') if s else '未连接')
        self.count.setText(f'{sum(s.ready for s in self.sessions.values())} 路在线' if self.sessions else '')
    def config(self):
        dlg=Config(self.w,self)
        if not dlg.exec():return
        p=dlg.p;self.profiles[p.channel]=p
        host=getattr(self.w,'desktop_host',None)
        if host and hasattr(host,'studio'):host.studio.profiles()
        else:self.w.cfg.setValue('profiles',json.dumps([asdict(a) for a in self.profiles.values()],ensure_ascii=False));self.w.cfg.sync()
        if dlg.do_connect:self.start(p)
    def toggle(self):
        k=self.choose.currentText()
        if k in self.sessions:self.disconnect(k)
    def start(self,p):
        if p.channel in self.sessions or p.channel not in self.info:return self.w.error('通道已打开或枚举状态变化，请刷新')
        try:
            self.serial+=1;s=Session(p,self.serial);s.start()
        except Exception as exc:self.w.error(str(exc));return
        self.sessions[p.channel]=s;self.populate(p.channel);self.sources[s.index]=s;self.filter.addItem(self.label(s.index),s.index);self.sync();self.w.pages.setCurrentWidget(self)
    def label(self,i):
        p=self.sources[i].p;return (p.alias+' · ' if p.alias else '')+p.channel
    def disconnect(self,k):
        s=self.sessions[k]
        if not s.stop():self.w.error('驱动仍在退出，稍后再试');return False
        if getattr(s,'release_error',False):self.w.error('驱动释放未确认，建议退出程序后重新扫描')
        while not s.queue.empty():self.pump()
        if self.record:self.recordlost+=s.lost+getattr(s,'driver_overruns',0)-self.startlost.get(s.index,0)
        del self.sessions[k]
        if not self.sessions:self.finish_record()
        self.populate();self.filter.removeItem(self.filter.findData(s.index));self.sources.pop(s.index,None)
        for key in list(self.monitor.rows):
            if key[0]==s.index:self.monitor.rows.pop(key);self.monitor.dirty.discard(key)
        self.live={k:r for k,r in self.live.items() if k[0]!=s.index};self.selected=None;self.preview.store.replace([]);self.detail.setText('请选择在线报文');self.sync();self.refresh(True);self.pump();return True
    def stop_all(self):
        for k in list(self.sessions):self.disconnect(k)
        return not self.sessions
    def select(self,k):self.selected=k;self.decode()
    def show_snapshot(self,a):
        self.lock.setChecked(True);self.selected=a.key;self.decode(a)
    def decode(self,snapshot=None):
        if self.selected not in self.live:return
        a=snapshot or self.live[self.selected][0];s=self.sources[a.channel];db=s.db if s.db is not None else self.w.db
        self.detail.setText(f"{self.label(a.channel)}   ·   0x{a.aid:X}   ·   {Path(s.p.dbc).name if s.db else '跟随主 DBC'}")
        try:
            if a.remote:raise ValueError('远程帧')
            rows=decode_message(a.data,db[a.aid,a.ext]);self.preview.store.replace([(v['name'],raw_display(v,raw),text(x),v['unit'],v['enums'].get(raw,'')) for v,raw,x in rows])
        except (KeyError,ValueError):self.preview.store.replace([]);self.detail.setText(self.detail.text()+' · 无匹配信号或长度不符')
    def pump(self):
        if not self.sessions and not self.states.store.rows:return
        for s in list(self.sessions.values()):
            batch=list(s.take())
            for a in batch:
                self.monitor.feed(a)
                if self.record and (not self.record.submit(a) or self.record.failed):self.recbtn.setText('录制异常 · 停止')
            if batch and hasattr(self,'sink'):self.sink(s,batch)
        self.states.store.replace([(k,s.p.alias,'FD' if s.p.fd else 'CAN','监听' if s.p.passive else '正常',s.error or getattr(s,'warning','') or ('在线' if s.ready else '连接中'),s.rx,s.lost,Path(s.p.dbc).name or '主库') for k,s in self.sessions.items()]);self.sync()
        for s in self.sessions.values():
            if s.error and not getattr(s,'reported',False):s.reported=True;self.w.statusBar().showMessage(s.p.channel+'   '+s.error);self.detail.setText(s.error)
        if not self.lock.isChecked() and (not hasattr(self,'sink') or self.isVisible()):self.refresh()
    def refresh(self,force=False):
        delta=self.monitor.poll()
        if not delta and not force:return
        self.live.update(delta);i=self.filter.currentData();self.keys=[k for k in self.live if k[0] in self.sources and (i is None or k[0]==i)]
        self.agg.store.replace([(self.label(a.channel),hex(a.aid)+(' EXT' if a.ext else ' STD'),'Rx' if a.rx else 'Tx',n,ch,round(dt,3) if dt else '—',a.data.hex(' ')) for a,n,ch,dt in (self.live[k] for k in self.keys)])
        self.recent=[a for a in self.monitor.recent if a.channel in self.sources and (i is None or a.channel==i)]
        if self.trace.isVisible() or force:self.trace.store.replace([(self.label(a.channel),f'{a.ts:.6f}',hex(a.aid),('FD' if a.fd else 'CAN')+(' EXT' if a.ext else ''),'Rx' if a.rx else 'Tx',a.data.hex(' ')) for a in self.recent])
        if self.selected not in self.keys:self.selected=self.keys[0] if self.keys else None
        if self.selected:self.agg.selectRow(self.keys.index(self.selected));self.decode()
        else:self.preview.store.replace([])
