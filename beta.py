from ui.floating import tool_pin
from core.presets import describe
from core.precision import text,raw_display,physical
from live import *
import shell9
from ui.workbench import Window as Analysis
from ui.composer import Composer
from ui.tools_tx import Tasks
from ui.legacy import DbcLegacy
from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import QPlainTextEdit
from pathlib import Path
import tempfile
if len(TYPES)==3:TYPES.append('信号监控')
HOME=Path(sys.executable).parent/'工作数据' if getattr(sys,'frozen',False) else ROOT.parents[1]/'数据/BusLens/V4.0.0'

class Context:
    def __init__(self,w):
        self.base=w;self.channels=w.channels;self.workspace=w.workspace;self.cfg=w.cfg;self.db=w.db;self.path=getattr(w,'db_path','');self.current=None
    def browse(self):
        p=QFileDialog.getOpenFileName(self.body,'加载本任务数据库','','DBC (*.dbc)')[0]
        if p:
            try:self.install(parse_dbc(p)[0],p)
            except Exception as e:self.body.status.setText(str(e))
    def install(self,db,p):
        t=self.body
        if t.active or t.editor.pending or t.frames:raise ValueError('请新建任务页或先停止并清空当前列表')
        self.path=p;self.db=db;t.editor.database(p);t.reload();t.dbname.setText(Path(p).name);t.dbname.setToolTip(str(p))
    def error(self,text):self.body.status.setText(text)

class EnumEditor(QStyledItemDelegate):
    def createEditor(self,parent,option,index):
        t=self.parent();i=t.grid.currentRow()
        if 0<=i<len(t.frames):
            f=t.frames[i];s=t.w.db[f.aid,f.ext]['signals'][index.row()]
            if s['enums']:
                c=QComboBox(parent);c.setEditable(True)
                for r,name in sorted(s['enums'].items()):c.addItem(f"{text(physical(s,r))} · {name}")
                return c
        return super().createEditor(parent,option,index)
    def setEditorData(self,ed,ix):
        if isinstance(ed,QComboBox):ed.setEditText(str(ix.data()))
        else:super().setEditorData(ed,ix)
    def setModelData(self,ed,model,ix):
        if isinstance(ed,QComboBox):model.setData(ix,ed.currentText().split(' · ')[0])
        else:super().setModelData(ed,model,ix)

class Sender(QDialog):
    def __init__(self,host,dbc):
        super().__init__(host,Qt.Window);self.host=host;self.dbc=dbc;self.setWindowTitle(('DBC 信号' if dbc else '普通')+'发送 · 目标通道需显式选择');self.resize(1250 if dbc else 1000,730);l=QVBoxLayout(self);self.tabs=QTabWidget();l.addWidget(self.tabs);self.tabs.setTabsClosable(True);self.tabs.tabCloseRequested.connect(self.remove);self.tabs.setCornerWidget(button('＋ 任务页',self.add));self.n=0;self.add();tool_pin(self)
    def pages(self):return [self.tabs.widget(i) for i in range(self.tabs.count())]
    def remove(self,i):
        t=self.tabs.widget(i)
        if (t.active or t.frames or t.editor.pending) and QMessageBox.question(self,'关闭任务页','停止任务并移除该页（未导出的列表将丢失）？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        t.stop();self.tabs.removeTab(i);t.deleteLater()
        if not self.tabs.count():self.add()
    def add(self):
        ctx=Context(self.host.engine);e=Composer(ctx);e.targets();e.snapshot=lambda:self.snapshot(t);b=e.layout().itemAt(0).layout().itemAt(2).widget();b.clicked.disconnect();b.clicked.connect(lambda:self.snapshot(t));t=DbcLegacy(ctx,e) if self.dbc else Tasks(ctx,e,True);ctx.body=t
        self.n+=1;self.tabs.setCurrentIndex(self.tabs.addTab(t,'任务 '+str(self.n)))
        if self.dbc:
            t.dbname=QLabel(Path(ctx.path).name or '未绑定 DBC');t.dbname.setMaximumWidth(200);t.dbname.setToolTip(ctx.path);from ui.message_search import install_search
            install_search(t)
            t.enum_delegate=EnumEditor(t);t.signals.setItemDelegateForColumn(3,t.enum_delegate)
            if ctx.db:e.database(ctx.path)
        else:
            e.table.hide();e.messages.hide();e.files.hide()
        def check(invert):
            if t.active:return
            for i in range(t.grid.rowCount()):
                x=t.grid.item(i,0);x.setCheckState(Qt.Unchecked if invert and x.checkState()==Qt.Checked else Qt.Checked)
        def move(step):
            i=t.grid.currentRow();j=i+step
            if t.active or not 0<=j<len(t.frames) or i<0:return
            t.grid.blockSignals(True);t.frames[i],t.frames[j]=t.frames[j],t.frames[i]
            for col in range(t.grid.columnCount()):
                a=t.grid.takeItem(i,col);b=t.grid.takeItem(j,col);t.grid.setItem(i,col,b);t.grid.setItem(j,col,a)
            t.grid.blockSignals(False);t.grid.selectRow(j)
            if self.dbc:t.select(j)
        def single():
            i=t.grid.currentRow()
            if i<0 or t.active:return t.status.setText('请选择空闲列表中的一行')
            if self.dbc:t.select(i)
            else:e.use_frame(t.frames[i])
            e.targets()
            if not e.send.isEnabled():return t.status.setText('先选择正常模式的空闲目标通道')
            e.request()
        row(t.layout(),button('选中行单发',single),button('全选' ,lambda:check(False)),button('反选',lambda:check(True)),button('上移',lambda:move(-1)),button('下移',lambda:move(1)),None,'点击即发 · 关闭窗口停止任务，切页不停止')
        from ui.studio import frame_controls
        frame_controls(self,t)
        for btn in t.findChildren(QPushButton):btn.setAutoDefault(False);btn.setDefault(False)
        return t
    def snapshot(self,t):self.host.studio.get_frame(t,self.dbc)
    def hideEvent(self,ev):
        for t in self.pages():t.stop()
        super().hideEvent(ev)

class Desktop(shell9.Window):
    def __init__(self,home=HOME):
        self.hardware_history={};self.hub=Hub();self.sends={};self.physical={};self.home=home;self.extra=[];super().__init__(home);self.light=self.styleSheet();self.setAcceptDrops(True);self.engine=Analysis(home);self.engine.desktop_host=self;self.engine.keep_alive=True;self.engine.root=ROOT;self.bus.engine=self.engine;self.ch=self.engine.channels;self.ch.sink=lambda s,b:self.bus.send(s.p.channel,b,s.db if s.db is not None else self.engine.db);self.engine.lab.sink=self.bus.replay;self.engine.tools.button.hide();self.engine.conf.hide();self.engine.shortcuts[0].setEnabled(False);self.engine.tools.open=lambda k:self.open_tool(k);self.poll=QTimer(self);self.poll.timeout.connect(self.update_devices);self.poll.start(350);self.theme(self.ini.value('dark',False,type=bool));self.update_devices();self.shortcuts=[]
        path=self.ini.value('main_db','')
        if path and Path(path).is_file():
            try:parse_dbc(path);self.engine.load(path)
            except Exception:self.tag.setText('主库未恢复')
        for key,fn in [('Ctrl+O',self.openlog),('Ctrl+D',self.dbc),('Ctrl+N',lambda:self.new(0)),('Ctrl+S',self.save),('F12',self.halt)]:
            sc=QShortcut(QKeySequence(key),self);sc.setContext(Qt.ApplicationShortcut);sc.activated.connect(fn);self.shortcuts.append(sc)
        from display import Display
        self.display=Display(self)
        self._exiting=False;self.autosave=QTimer(self);self.autosave.setSingleShot(True);self.autosave.setInterval(480);self.autosave.timeout.connect(self.auto_write)
        for d in self.views.values():
            if d.widget().kind in (2,3):d.widget().render(True)
        from ui.studio import Studio
        self.studio=Studio(self)
        from ui.wave36 import equip
        equip(self)
    def auto_write(self):
        if self._exiting:return
        if self.studio.file:return self.studio.changed()
        self._autosaving=True
        try:self.save()
        finally:self._autosaving=False
    def queue_save(self,*_):
        if hasattr(self,'autosave') and not self._exiting:self.autosave.start()
    def publish_manual(self,key,data,db,stamp):
        self.bus.maps['手动解析']=db
        try:f=Frame(stamp,key[0],bytes(data),key[1],len(data)>8)
        except ValueError:return
        for dock in list(self.views.values()):
            v=dock.widget()
            if v.kind in (2,3):v.receive(('手动解析',[f]))
    def make_view(self,k,s):
        if k in (2,3):
            from ui.watch import Watch
            return Watch(self,k,s)
        return View(self,k,s)
    def defaults(self):
        super().defaults();list(self.views.values())[-1].widget().channel.setCurrentIndex(0)
    def devices(self):
        super().devices();self.tree.setHeaderLabels(['设备 / 通道','启动','停止']);self.hw=QTreeWidgetItem(['PCAN · 请手动扫描']);self.tree.insertTopLevelItem(0,self.hw);self.hw.setFirstColumnSpanned(True);self.hw.setExpanded(True);self.tree.itemDoubleClicked.disconnect();self.tree.itemDoubleClicked.connect(self.double);l=self.device.widget().layout();l.itemAt(l.count()-1).layout().itemAt(1).widget().setText('停止模拟');row(l,button('扫描 PCAN',self.scan),button('通道参数',self.configure));self.device.setMaximumWidth(405);self.detail.setTextFormat(Qt.PlainText);self.detail.setMaximumHeight(104);self.report_btn=button('连接诊断 / 复制详情',self.report);l.addWidget(self.report_btn)
    def double(self,item,col):
        if col or not item.parent():return
        ch=item.data(0,Qt.UserRole)
        if ch in CHANNELS:self.config(ch)
        else:self.configure(ch)
    def sync(self):
        super().sync()
        if hasattr(self,'ch'):self.update_devices()
    def details(self,*_):
        a=self.tree.currentItem();k=a.data(0,Qt.UserRole) if a else None
        if not k or k in CHANNELS:return super().details()
        s=self.ch.sessions.get(k);p=self.ch.profiles.get(k)
        if s:line=s.error or getattr(s,'warning','') or (f'Rx {s.rx} · 队列丢弃 {s.lost}' if s.ready and s.rx else getattr(s,'phase','初始化中'))
        else:line='未启动' if k in self.ch.info else '尚未枚举，请扫描'
        self.detail.setText(k+'\n'+line[:95]+('…' if len(line)>95 else '')+'\n'+((p.alias+' · '+('监听' if p.passive else '正常')+' · '+(Path(p.dbc).name or '主库')) if p else '双击配置'))
        self.detail.setToolTip(line)
    def report_text(self):
        blocks=[]
        for key in sorted(set(self.ch.info)|set(self.ch.sessions)|set(self.hardware_history)):
            s=self.ch.sessions.get(key);p=s.p if s else self.ch.profiles.get(key);rows=[key]
            if s:
                rows.append(s.error or getattr(s,'phase','运行中'));rows.append(f'Rx {s.rx} · 队列丢弃 {s.lost} · 驱动溢出 {getattr(s,"driver_overruns",0)} · 状态事件 {getattr(s,"events",0)}')
                if getattr(s,'last_event',''):rows.append('最近事件：'+s.last_event)
            elif key in self.hardware_history:rows.append('上次异常：'+self.hardware_history[key])
            else:rows.append('枚举状态：'+{0:'不存在',1:'空闲',2:'已占用',3:'PCAN-View 使用中'}.get(self.ch.info[key][0],'未知'))
            if p:
                try:rows.extend([('CAN FD' if p.fd else '经典 CAN')+' · '+('只监听' if p.passive else '正常收发'),describe(p)])
                except Exception as e:rows.append(str(e))
            blocks.append('\n'.join(rows))
        return '\n\n'.join(blocks) or '当前没有已枚举通道，请先扫描 PCAN。'
    def report(self):
        d=QDialog(self);d.setWindowTitle('连接诊断 · 本次运行');d.resize(740,460);l=QVBoxLayout(d);t=QPlainTextEdit();t.setReadOnly(True);t.setPlainText(self.report_text());l.addWidget(t);row(l,button('刷新详情',lambda:t.setPlainText(self.report_text())),button('复制详情',lambda:QApplication.clipboard().setText(t.toPlainText())),button('关闭',d.accept));d.exec();d.deleteLater()
    def scan(self):
        try:self.ch.scan()
        except Exception as e:return QMessageBox.warning(self,'PCAN 扫描失败',str(e))
        self.rebuild_hw()
    def rebuild_hw(self):
        self.hw.takeChildren();self.physical={}
        for k in sorted(set(self.ch.info)|set(self.ch.sessions)|set(self.ch.profiles)):
            it=QTreeWidgetItem(self.hw,[k]);it.setData(0,Qt.UserRole,k);a=button('▶',lambda key=k:self.configure(key));b=button('■',lambda key=k:self.disconnect_hw(key));self.tree.setItemWidget(it,1,a);self.tree.setItemWidget(it,2,b);self.physical[k]=(it,a,b)
        self.hw.setText(0,f'PCAN · 枚举 {len(self.ch.info)} 路');self.hw.setExpanded(True);self.update_devices()
    def configure(self,k=None):
        if k in self.physical:self.tree.setCurrentItem(self.physical[k][0])
        if k in self.ch.sessions:
            session=self.ch.sessions[k]
            if not session.error:return self.summary()
            if session.worker.is_alive() or getattr(session,'release_error',False):return self.report()
            if not self.ch.disconnect(k):return
            self.rebuild_hw()
        self.ch.preferred=k
        try:self.ch.config()
        finally:
            self.ch.preferred=None;self.rebuild_hw()
            if k in self.physical:self.tree.setCurrentItem(self.physical[k][0])
    def disconnect_hw(self,k):
        if k not in self.ch.sessions:return
        if QMessageBox.question(self,'停止通道',k+' 将停止该通道任务并断开。继续？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        s=self.ch.sessions[k]
        if s.owner and hasattr(s.owner,'stop'):s.owner.stop()
        self.ch.disconnect(k);self.rebuild_hw()
    def update_devices(self):
        c=self.ch
        if set(c.sessions)-self.physical.keys():return self.rebuild_hw()
        if self.ini.value('dark',False,type=bool):
            for ch,(it,_,_) in self.buttons.items():it.setForeground(0,QColor('#78f3c2' if ch in self.bus.online else '#bcd4ea'))
        for k,(item,a,b) in self.physical.items():
            s=c.sessions.get(k);ready=c.info.get(k,(0,False))[0]==1;p=c.profiles.get(k);name=(p.alias+' · ' if p and p.alias else '')+k
            if s and s.error:
                if getattr(s,'_ui_error',None)!=s.error:
                    s._ui_error=s.error;self.hardware_history[k]=s.error;self.tree.setCurrentItem(item);self.report_btn.setText('⚠ 连接诊断 / 复制详情');self.report_btn.setToolTip(str(s.error))
                state='接收失败' if getattr(s,'ever_ready',False) else '启动失败'
            elif s:state='总线告警' if getattr(s,'warning','') else '监听' if s.ready and s.p.passive else '在线' if s.ready else '连接中'
            else:state={1:'空闲',2:'其他客户端占用',3:'PCAN-View 占用'}.get(c.info.get(k,(0,))[0],'不可用' if k in c.info else '未枚举')
            retry=bool(s and s.error and not s.worker.is_alive() and not getattr(s,'release_error',False))
            item.setText(0,f'{state} · {name}');item.setToolTip(0,name+'\n'+((s.error or getattr(s,'warning','') or state) if s else state));a.setEnabled(retry or (not s and ready));a.setText('↻' if retry else '▶');a.setToolTip('清理已结束会话，重新配置（不自动连接）' if retry else '保存并连接');b.setEnabled(bool(s))
        for d in self.views.values():
            if d.widget().kind in (0,1):d.widget().status()
        self.details();busy=0
        for d in self.sends.values():
            for i,t in enumerate(d.pages()):
                active=bool(t.active or t.editor.pending);busy+=active;d.tabs.setTabText(i,('● ' if active else '')+f'任务 {i+1} · '+(t.active.p.channel if t.active else t.editor.target.currentText().split(' · ')[-1]))
        sessions=list(c.sessions.values());diag=self.engine.tools.diag.job;busy+=int(bool(diag and diag.isRunning()));rec='录制中' if c.record or (hasattr(self,'studio') and self.studio.logs.job) else '未录制';lost=sum(s.lost for s in sessions);self.statusBar().showMessage(f' PCAN 在线 {sum(s.ready for s in sessions)}   |   模拟 {len(self.bus.online)}   |   视图 {len(self.views)}   |   发送 / 诊断 {busy}   |   {rec}   |   接收丢弃 {lost}   |   回放 {"运行" if self.engine.lab.play else "停止"}   |   F12 停止任务');self.tag.setText('  '+('PCAN 在线' if any(s.ready and not s.done.is_set() and not s.error for s in sessions) else 'PCAN 连接异常' if any(s.error for s in sessions) else 'PCAN 连接中' if sessions else '未连接 PCAN')+'  ');self.tag.setStyleSheet('padding:5px;font-weight:bold;color:white;background:'+('#b54b15' if sessions else '#526881'))
        if c.record and (c.record.failed or c.record.dropped):self.tag.setText('录制异常 · 请停止检查')
    def toolbar(self):
        super().toolbar();t=self.findChild(QToolBar,'toolbar');self.tag=t.findChildren(QLabel)[-1];m=self.menus
        for i in (3,4,5,6):m[i].clear()
        for i,actions in {2:[('独立日志分析…',lambda:self.extra_analysis(True)),('独立手动解析',self.extra_analysis),('离线解析工作台',self.manual)],3:[('普通发送',lambda:self.sender(False)),('DBC 发送',lambda:self.sender(True)),('离线数据回放',lambda:self.open_tool('replay')),('停止全部发送与诊断 F12',self.halt)],4:[('CAN UDS 诊断',lambda:self.open_tool('uds')),('通道状态与统计',self.summary),('通道配置…',self.configure),('硬件 BLF 录制 / 停止',self.record),('任务状态',self.tasks),('断开全部硬件…',self.disconnect_all)],5:[('绑定 DBC…',self.dbc),('日志分析…',self.openlog),('日志转换与校验',self.convert),('手动解析与对比',self.manual),('启动双通道演示',self.demo),('停止全部模拟',self.stop)],6:[('浅色',lambda:self.theme(False)),('深色',lambda:self.theme(True)),('保存当前工作区',self.save),('恢复出厂布局（移除视图）…',self.reset)]}.items():
            for title,fn in actions:m[i].addAction(title,lambda checked=False,f=fn:f())
    def summary(self):
        self.engine.pages.setCurrentWidget(self.ch);self.show_engine()
    def record(self):
        c=self.ch
        if c.record:
            c.pump();c.finish_record();self.update_devices();QMessageBox.information(self,'录制状态',self.engine.statusBar().currentMessage() or '已停止，请核对文件');return
        if not any(s.ready for s in c.sessions.values()):return QMessageBox.information(self,'录制','请先启动真实通道。模拟及回放数据不会写入硬件日志。')
        d=QDialog(self);d.setWindowTitle('全部物理通道 · BLF');l=QFormLayout(d);mode=combo(['不分卷','按帧数','按秒','近似大小 MiB']);n=QSpinBox();n.setRange(1,999999999);n.setValue(1000000);mode.currentIndexChanged.connect(lambda i:n.setValue([1,1000000,600,100][i]));l.addRow('方式',mode);l.addRow('阈值',n);l.addRow(button('选择新文件…',d.accept))
        if d.exec():c.split_record=mode.currentIndex(),n.value();c.record_dialog();self.update_devices()
    def tasks(self):
        rows=[f'{k}: Rx {s.rx} 丢弃 {s.lost} · {s.error or ("任务占用" if s.owner else "无列表任务")}' for k,s in self.ch.sessions.items()];rows.extend(f'{d.windowTitle().split(" ·")[0]} {i+1} · {t.status.text()}' for d in self.sends.values() for i,t in enumerate(d.pages()));r=self.ch.record
        if r:rows.append(f'BLF 写入 {r.written} · 丢弃 {r.dropped} · 失败 {r.failed}')
        QMessageBox.information(self,'任务与统计','\n'.join(rows) or '无硬件会话 / 无发送列表')
    def disconnect_all(self):
        if QMessageBox.question(self,'全部断开','停止所有任务并断开全部 PCAN 通道？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:self.halt();self.ch.stop_all();self.rebuild_hw()
    def sender(self,dbc):
        if dbc not in self.sends:self.sends[dbc]=Sender(self,dbc)
        d=self.sends[dbc];d.show();d.raise_();d.activateWindow();return d
    def put(self,t,f,dbc,db):
        if f.remote or t.active or t.editor.pending:return t.status.setText('不接收远程帧或运行中修改')
        try:
            if dbc:
                if not db or (f.aid,f.ext) not in db:raise ValueError('来源未匹配 DBC')
                from core.bindings import fingerprint
                if db is not t.w.db and fingerprint(db)!=fingerprint(t.w.db):t.w.install(db,'来源视图数据库')
            t.append(replace(f,ts=0,channel=0,rx=False),100,1,False);t.status.setText('快照已加入或定位到已有项，请核对数据、勾选及目标')
        except Exception as e:t.status.setText(str(e))
    def route(self,f,dbc,db):
        if f.remote:return QMessageBox.warning(self,'快照','远程帧不能作为数据发送')
        d=self.sender(dbc);t=d.tabs.currentWidget()
        if d.tabs.count()>1:
            labels=[d.tabs.tabText(i) for i in range(d.tabs.count())]+['新建任务页'];label,ok=QInputDialog.getItem(d,'快照目标','选择任务页（不会自动发送）',labels,d.tabs.currentIndex(),False)
            if not ok:return
            if label==labels[-1]:t=d.add()
            else:d.tabs.setCurrentIndex(labels.index(label));t=d.tabs.currentWidget()
        if t.active or (dbc and t.frames and db is not t.w.db):t=d.add()
        self.put(t,f,dbc,db)
    def halt(self):
        for d in self.sends.values():
            for t in d.pages():t.stop()
        self.engine.tools.diag.stop()
        for k in ('raw','dbc'):self.engine.tools.windows[k].body.stop()
    def open_tool(self,k):
        if k in ('raw','dbc'):return self.sender(k=='dbc')
        d=self.engine.tools.windows[k];d.show();d.raise_();d.activateWindow();return d
    def save(self):
        if hasattr(self,'studio') and self.studio.file:return self.studio.write(self.studio.file)
        if hasattr(self,'studio'):self.studio.defaults_meta()
        if hasattr(self,'engine') and hasattr(self.engine,'db_path'):self.ini.setValue('main_db',self.engine.db_path)
        super().save()
        if hasattr(self,'studio') and not getattr(self,'_autosaving',False):self.studio.layout.checkpoint()
    def show_engine(self):self.engine.show();self.engine.raise_();self.engine.activateWindow()
    def manual(self):self.engine.pages.setCurrentIndex(0);self.engine.workspace.collapse();self.engine.right.show();self.show_engine()
    def extra_analysis(self,log=False):
        a=Analysis(self.home);a.desktop_host=self;a.root=ROOT;a.setAttribute(Qt.WA_DeleteOnClose);a.conf.hide();a.channelbar.hide();a.shortcuts[0].setEnabled(False);a.shortcuts[3].setEnabled(False);a.nav[1].hide();a.setWindowTitle('独立离线分析 · 只读数据源');a.tools.button.hide();self.extra.append(a);a.destroyed.connect(lambda *_:self.extra.remove(a) if a in self.extra else None)
        from ui.wave36 import compact
        compact(self,a);a.show()
        if log:a.workspace.reveal();a.log_open()
        else:a.workspace.collapse()
        return a
    def openlog(self):
        p=QFileDialog.getOpenFileName(self,'打开日志','','CAN (*.asc *.trc *.blf)')[0]
        if p:self.engine.workspace.reveal();self.show_engine();self.engine.run_job(p)
    def convert(self):self.engine.workspace.reveal();self.show_engine();self.engine.convert()
    def dbc(self):self.studio.dbc()
    def inspect_frame(self,f,db):
        if f.remote or (f.aid,f.ext) not in db:return QMessageBox.information(self,'报文详情',f'{hex(f.aid)} · 未匹配有效信号，请先绑定 DBC\n{f.data.hex(" ")}')
        d=QDialog(self,Qt.Window);d.setWindowTitle(f'报文快照 · {hex(f.aid)} · 仅内存编辑');d.setAttribute(Qt.WA_DeleteOnClose);l=QVBoxLayout(d);raw=QLineEdit(f.data.hex(' ').upper());l.addWidget(raw);t=Grid('名称 Raw 实际值 单位 枚举 起始位 位长 注释');l.addWidget(t);bits=table(['字节','7','6','5','4','3','2','1','0','HEX']);l.addWidget(bits);d.resize(960,650);msg=db[f.aid,f.ext];status=QLabel();l.addWidget(status)
        for i in range(10):bits.setColumnWidth(i,56)
        def update():
            try:
                data=bytes.fromhex(raw.text());rows=decode_message(data,msg);t.store.replace([(s['name'],raw_display(s,r),text(x),s['unit'],s['enums'].get(r,''),s['start_bit'],s['length'],s['comment']) for s,r,x in rows]);bits.setRowCount(0)
                for i,v in enumerate(data):fill(bits,i,[i,*f'{v:08b}',f'{v:02X}'])
                status.setText('相对原始快照变化字节：'+(', '.join(str(i) for i,x in enumerate(data) if x!=f.data[i]) or '无'))
            except Exception as e:status.setText(str(e));t.store.replace([]);bits.setRowCount(0)
        def bit(i,j):
            if 1<=j<=8:
                b=bytearray.fromhex(raw.text());b[i]^=1<<(8-j);raw.setText(b.hex(' ').upper())
        bits.cellDoubleClicked.connect(bit);raw.textChanged.connect(update);tool_pin(d);row(l,'双击位翻转',button('复原',lambda:raw.setText(f.data.hex(' ').upper())));update();d.show()
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        paths=[Path(u.toLocalFile()) for u in e.mimeData().urls()]
        if len(paths)==1 and paths[0].suffix.lower()=='.dbc':self.studio.dbc(str(paths[0]))
        elif len(paths)==1 and paths[0].suffix.lower()=='.blws':self.studio.switch(paths[0])
        else:self.show_engine();self.engine.workspace.open_paths(paths)
        e.acceptProposedAction()
    def theme(self,dark):
        from ui.wave36 import transition
        transition(self,dark)
    def apply_theme(self,dark):
        self.ini.setValue('dark',dark);css=self.light
        if dark:
            for a,b in {'#19364d':'#dce7fa','#e7ebef':'#141d26','#f6f8fa':'#202d39','#d7e9f7':'#254566','#f1f5f8':'#223143','white':'#172432','#cce6ff':'#3a618b','#173955':'#f3f7ff','#e9eef3':'#243447','#e8eef3':'#233343','#e3eff8':'#243447','#dceeff':'#355879','#e2effb':'#355879'}.items():css=css.replace(a,b)
            css='QWidget{background:#202d39}'+css
        self.setStyleSheet(css)
        if hasattr(self,"display"):self.display.refresh()
        for ch,(it,_,_) in self.buttons.items():it.setForeground(0,QColor('#89d7bc' if dark else '#306589'))
    def help(self):QMessageBox.information(self,'观澜 V4.0.0','信号监控 / 曲线：空白处右键或双击添加，选择源、报文、信号。\n列表支持拖入 DBC 信号，更多菜单可导出方案。\n启动扫描 → 选择物理通道 → 保存并连接。启动不连接、不恢复发送。\nCAN1–4 为模拟，PCAN_ 为硬件，回放 CH 为日志。\n视图操作可绑定独立 DBC，双击信号绘图。逐帧最近 800 条。\nCtrl+O 日志 · Ctrl+D 主库 · Ctrl+N 视图 · Ctrl+S 工作区 · Ctrl+Shift+S 另存\nF12 停止发送列表及诊断。退出前请导出任务列表。')
    def closeEvent(self,e):
        if any(t.active or t.editor.pending for d in self.sends.values() for t in d.pages()) or self.ch.record or self.ch.sessions:
            if QMessageBox.question(self,'退出','将停止任务、录制并断开所有硬件。确认退出？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:e.ignore();return
        if not self.studio.before_close():e.ignore();return
        for a in list(self.extra):
            if not a.close():e.ignore();return
        self.halt();self.engine.keep_alive=False
        if not self.engine.close():self.engine.keep_alive=True;e.ignore();return
        self._exiting=True;self.autosave.stop();self.poll.stop();self.bus.clock.stop();self.bus.timer.stop()
        if not self.studio.file:self.save()
        e.accept()
