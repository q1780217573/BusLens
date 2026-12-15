from ui.floating import Dock,menu_for
from base9 import *

class Draft(QDialog):
    def __init__(self,parent,title):
        super().__init__(parent);self.setWindowTitle(title+' · 离线草稿');self.resize(790,430);lay=QVBoxLayout(self);self.tabs=QTabWidget();self.tabs.setTabsClosable(True);self.tabs.tabCloseRequested.connect(self.remove);self.tabs.setCornerWidget(button('＋ 新增任务页',self.add));lay.addWidget(self.tabs);lay.addWidget(QLabel('仅用于布局体验 · 不连接设备，不发送数据，退出程序后草稿不保留'));self.seq=0;self.add()
    def remove(self,i):
        w=self.tabs.widget(i);self.tabs.removeTab(i);w.deleteLater()
        if not self.tabs.count():self.add()
    def add(self):
        self.seq+=1;w=QWidget();l=QVBoxLayout(w);ch=combo(CHANNELS);aid=QLineEdit('214');aid.setMaximumWidth(72);data=QLineEdit('E8 03 DC 05 03 01 8A 2F');t=table(['目标','ID (Hex)','长度','数据 (Hex)']);t.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        def push():
            try:
                b=bytes.fromhex(data.text());n=int(aid.text(),16)
                if not 0<=n<=0x7ff or len(b)>8:raise ValueError
            except ValueError:return QMessageBox.warning(self,'检查草稿','演示仅支持标准帧 ID 000–7FF 和不超过 8 字节 HEX 数据。')
            fill(t,t.rowCount(),[ch.currentText(),f'{n:03X}',len(b),b.hex(' ').upper()])
        row(l,'模拟通道',ch,'ID',aid,'DATA',data,button('加入草稿',push));l.addWidget(t);row(l,button('移除选中行',lambda:t.removeRow(t.currentRow())),None,'发送功能未接入');self.tabs.setCurrentIndex(self.tabs.addTab(w,'任务 '+str(self.seq)))

class Window(QMainWindow):
    def __init__(self,home=DATA):
        super().__init__();home.mkdir(exist_ok=True,parents=True);self.ini=QSettings(str(home/'工作区V4.0.0.ini'),QSettings.IniFormat);self.bus=self.hub;self.views={};self.serial=0;self.draft=None;self.setWindowIcon(QIcon(str(ROOT/'app.ico')));self.setWindowTitle('BusLens · 观澜 4.0.0   |   CAN / CAN FD 工作台');self.resize(1460,890);self.setDockNestingEnabled(True);self.setTabPosition(Qt.AllDockWidgetAreas,QTabWidget.South);self.setDockOptions(self.dockOptions()|QMainWindow.AllowNestedDocks|QMainWindow.AllowTabbedDocks|QMainWindow.GroupedDragging)
        self.setStyleSheet('''QWidget{font:13px "Microsoft YaHei UI";color:#19364d} QMainWindow{background:#e7ebef} QToolBar{background:#f6f8fa;border-bottom:1px solid #c7d4df;padding:3px;spacing:3px} QToolButton{padding:4px 9px;border:1px solid transparent} QToolButton:hover,QPushButton:hover{background:#e2effb;border:1px solid #8bbbe4} QDockWidget::title{background:#d7e9f7;padding:4px;font-weight:600} QDockWidget>QWidget{background:#f6f8fa} QAbstractItemView{alternate-background-color:#f1f5f8;background:white;selection-background-color:#cce6ff;selection-color:#173955;border:1px solid #ced8e0} QHeaderView::section{background:#e9eef3;padding:4px;border:0;border-right:1px solid #d0d9e1} QTreeView::item{height:24px} QPushButton,QComboBox,QLineEdit{padding:3px 6px;background:white;border:1px solid #bacbd8;border-radius:2px;min-height:18px} QPushButton:disabled{color:#9aa8b3;background:#edf1f4} QPushButton:checked{background:#fff0ce;color:#984600} QMainWindow::separator{width:5px;height:5px;background:#d4dfe8} QMainWindow::separator:hover{background:#55a5dd} QTabBar::tab{padding:5px 12px;background:#e8eef3} QTabBar::tab:selected{background:white;border-bottom:2px solid #1975c2} QStatusBar{background:#e3eff8} QMenu{background:white} QMenu::item{padding:6px 24px} QMenu::item:selected{background:#dceeff}''')
        self.devices();self.toolbar();self.bus.changed.connect(self.sync);self.sync();self.restore()
    def devices(self):
        d=self.device=Dock('设备管理',self);d.setObjectName('device');w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(5,4,5,4);d.setWidget(w);self.addDockWidget(LEFT,d);t=self.tree=QTreeWidget();t.setHeaderLabels(['模拟设备','启动','停止']);t.setIndentation(13);t.setMinimumWidth(220);t.header().setStretchLastSection(False);t.header().setSectionResizeMode(0,QHeaderView.Stretch);t.setColumnWidth(1,47);t.setColumnWidth(2,47);l.addWidget(t);a=QTreeWidgetItem(t,['虚拟 PCIe · 4 路']);a.setFirstColumnSpanned(True);self.buttons={}
        for ch in CHANNELS:
            item=QTreeWidgetItem(a,[ch]);start=button('▶',lambda c=ch:self.config(c));stop=button('■',lambda c=ch:self.bus.set(c,False));t.setItemWidget(item,1,start);t.setItemWidget(item,2,stop);self.buttons[ch]=(item,start,stop);item.setData(0,Qt.UserRole,ch)
        a.setExpanded(True);t.itemDoubleClicked.connect(lambda a,c:self.config(a.data(0,Qt.UserRole)) if c==0 and a.parent() else None);self.detail=QLabel();self.detail.setWordWrap(True);l.addWidget(self.detail);t.currentItemChanged.connect(self.details);t.setCurrentItem(a.child(0));row(l,button('演示双通道',self.demo),button('全部停止',self.stop));d.setMinimumWidth(235);d.setMaximumWidth(336)
    def details(self,*_):
        a=self.tree.currentItem();ch=a.data(0,Qt.UserRole) if a else None;self.detail.setText((ch+'   ·   '+('模拟中' if ch in self.bus.online else '未启动')+'\n'+self.bus.cfg.get(ch,'CAN FD · 500K / 2M')) if ch else '双击通道设置演示参数')
    def config(self,ch):
        self.tree.setCurrentItem(self.buttons[ch][0]);dlg=QDialog(self);dlg.setWindowTitle(ch+' · 仅模拟参数');l=QFormLayout(dlg);rates=combo(['CAN FD · 500K / 2M','CAN FD · 500K / 4M','CAN · 500K','CAN · 250K']);rates.setCurrentText(self.bus.cfg.get(ch,'CAN FD · 500K / 2M'));l.addRow('协议与速率',rates);l.addRow(QLabel('仅用于信息展示，不更改硬件或模拟刷新率。'));buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);buttons.button(QDialogButtonBox.Ok).setText('启动模拟');buttons.button(QDialogButtonBox.Cancel).setText('取消');buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);l.addRow(buttons)
        if dlg.exec():self.bus.cfg[ch]=rates.currentText();self.bus.set(ch,True)
    def sync(self):
        for ch,(item,start,stop) in self.buttons.items():
            on=ch in self.bus.online;item.setText(0,('●  ' if on else '○  ')+ch);item.setForeground(0,QColor('#007759' if on else '#526778'));start.setEnabled(not on);stop.setEnabled(on)
        self.details();self.statusBar().showMessage(f'   离线模拟   |   活动通道 {len(self.bus.online)} / 4    ·    视图 {len(self.views)}    |    未加载 PCAN 驱动   ·   无硬件收发')
    def demo(self):
        if not self.views:self.defaults()
        for ch in CHANNELS[:2]:self.bus.set(ch,True)
    def stop(self):self.bus.online.clear();self.bus.changed.emit()
    def toolbar(self):
        t=self.addToolBar('工作台');t.setMovable(False);t.setObjectName('toolbar');self.menus={}
        for i,label in enumerate(['设备管理','视图管理','新增视图','发送数据','高级功能','工具集合','设置','帮助']):
            b=QToolButton();b.setText(label);b.setIcon(icon(i));b.setIconSize(QSize(29,29));b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon);t.addWidget(b)
            if i==0:b.clicked.connect(self.device.toggleViewAction().trigger)
            elif i==7:b.clicked.connect(self.help)
            else:
                m=QMenu(b);self.menus[i]=m;b.setMenu(m);b.setPopupMode(QToolButton.InstantPopup)
            if i in (0,2,5):t.addSeparator()
        self.menus[1].aboutToShow.connect(self.manage)
        for k,n in enumerate(TYPES):self.menus[2].addAction('新增 '+n,lambda _=False,j=k:self.new(j))
        self.menus[3].addAction('普通发送 · 离线草稿',self.open_draft);self.menus[4].addAction('模拟通道状态',self.summary);self.menus[5].addAction('启动双通道演示',self.demo);self.menus[5].addAction('停止全部模拟',self.stop);self.menus[6].addAction('保存当前布局',self.save);self.menus[6].addAction('恢复出厂布局（移除视图）…',self.reset)
        tag=QLabel('    仅模拟  /  4.0.0    ');tag.setStyleSheet('font-weight:bold;color:#9a570c;background:#fff1d8;padding:6px');t.addWidget(tag)
    def manage(self):
        m=self.menus[1];m.clear();m.addAction(self.device.toggleViewAction());m.addSeparator()
        for d in self.views.values():m.addAction(d.toggleViewAction())
        menu_for(self,m)
        for text,fn in [('重命名',self.rename),('移除视图',self.destroy_view)]:
            sub=m.addMenu(text)
            for key,d in self.views.items():sub.addAction(d.windowTitle(),lambda _=False,k=key,f=fn:f(k))
        m.addSeparator();m.addAction('恢复出厂布局（移除视图）…',self.reset)
    def rename(self,key):
        d=self.views[key];name,ok=QInputDialog.getText(self,'重命名','视图名称',text=d.windowTitle())
        if ok and name.strip():d.setWindowTitle(name.strip())
    def destroy_view(self,key):
        d=self.views.pop(key);self.bus.batch.disconnect(d.widget().receive);self.bus.changed.disconnect(d.widget().status);d.widget().dispose();d.redock();self.removeDockWidget(d);d.setObjectName('');d.deleteLater();self.sync();self.queue_save()
    def new(self,kind,state=None,split=False):
        state=state or {};self.serial+=1;key=state.get('id',f'view{self.serial}');d=Dock(state.get('name',TYPES[kind]+str(self.serial)),self);d.setObjectName(key);d.setWidget(self.make_view(kind,state));d.setMinimumWidth(410);base=next((v for v in reversed(list(self.views.values())) if not v.isFloating() and not v.isHidden()),None);self.views[key]=d;self.addDockWidget(RIGHT,d)
        if base:
            if split:self.splitDockWidget(base,d,Qt.Vertical)
            else:self.tabifyDockWidget(base,d)
        d.show();d.raise_();self.sync();self.queue_save();return d
    def defaults(self):
        self.device.setFloating(False);self.addDockWidget(LEFT,self.device);self.device.show();a=self.new(0,{'name':'CAN 视图1'});b=self.new(1,{'name':'CAN DBC 视图1','channel':'CAN1'},True);self.resizeDocks([a,b],[460,300],Qt.Vertical);self.resizeDocks([self.device,a],[264,1100],Qt.Horizontal)
    def reset(self):
        if QMessageBox.question(self,'恢复默认布局','将移除当前数据视图并重建默认视图，是否继续？')==QMessageBox.Yes:
            for key in list(self.views):self.destroy_view(key)
            self.defaults()
    def save(self):
        self.ini.setValue('views',json.dumps([dict(d.widget().state(),id=k,name=d.windowTitle()) for k,d in self.views.items()],ensure_ascii=False));self.ini.setValue('layout',getattr(self,'_roomy',None) or self.saveState(9));self.ini.setValue('geometry',self.saveGeometry());self.ini.setValue('profiles',json.dumps(self.bus.cfg));self.ini.sync()
        if self.ini.status()!=QSettings.NoError:self.statusBar().showMessage('工作区写入失败，请检查程序目录是否可写');return
        if not getattr(self,'_autosaving',False):self.statusBar().showMessage('布局、信号与曲线配置已保存 · 不自动恢复硬件或任务',3000)
    def restore(self):
        if not self.ini.contains('views'):self.defaults();return
        try:
            self.bus.cfg=json.loads(self.ini.value('profiles','{}'));states=json.loads(self.ini.value('views'));self.restoreGeometry(self.ini.value('geometry'))
            for s in states:self.new(s['kind'],s)
            self.serial=max([int(k[4:]) for k in self.views]+[0]);self.restoreState(self.ini.value('layout'),9);self.sync()
        except (KeyError,TypeError,ValueError,IndexError):
            for k in list(self.views):self.destroy_view(k)
            self.defaults();self.statusBar().showMessage('配置异常，已恢复默认工作台')
    def open_draft(self):
        if self.draft is None:self.draft=Draft(self,'普通发送')
        self.draft.showNormal();self.draft.raise_();self.draft.activateWindow()
    def summary(self):QMessageBox.information(self,'模拟通道状态','\n'.join(f'{ch}   '+('模拟中' if ch in self.bus.online else '未启动') for ch in CHANNELS))
    def help(self):QMessageBox.information(self,'BusLens 4.0.0','点击左下角「演示双通道」开始。\n新增视图默认叠成标签，拖动标题栏可分屏或浮动。\n× 隐藏视图，视图管理可恢复或移除。\n筛选、暂停、清空只影响当前视图；逐帧暂停期间不补历史。\n发送数据仅提供草稿，数据为内置示例，不加载真实设备。')
    def closeEvent(self,e):self.bus.timer.stop();self.save();super().closeEvent(e)

if __name__=='__main__':
    app=QApplication(sys.argv);app.setStyle('Fusion');w=Window();w.show();sys.exit(app.exec())

