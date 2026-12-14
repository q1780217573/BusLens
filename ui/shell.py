from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon,QPixmap,QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QToolBar,QToolButton,QLabel,QWidget,QSizePolicy,QPushButton,QButtonGroup
from .channels import Channels

paths=['M3 4h18v16H3zM3 10h18M10 4v16M14 15h4M16 13v4','M2 12h5l3-8 4 16 3-8h5','M3 3v18h18M6 15l4-5 4 3 6-8','M5 3h14v18H5zM8 8h8M8 12h8M8 16h5','M22 2 3 10l8 3 3 8 8-19M11 13 22 2','M2 12h4l3-5 4 10 3-5h6M4 4h16M4 20h16']

def icon(path,color):
    from display import svg_icon
    return svg_icon(path,color,24)

def install(w):
    w.channels=Channels(w);w.pages.addTab(w.channels,'多通道监控');w.pages.tabBar().hide()
    tb=QToolBar('CAN 通道',w);tb.setObjectName('channelbar');tb.setMovable(False);w.addToolBarBreak();w.addToolBar(tb)
    w.channelbar=tb;c=w.channels;conf=QPushButton('选择通道与参数…');conf.setObjectName('primary');conf.clicked.connect(c.config);w.conf=conf
    for item in (QLabel('   CAN    /   '),conf,c.choose,c.summary,c.button,c.count):tb.addWidget(item)
    spacer=QWidget();spacer.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);tb.addWidget(spacer);
    rail=QToolBar('导航',w);rail.setObjectName('rail');rail.setMovable(False);w.addToolBar(Qt.LeftToolBarArea,rail);w.rail=rail;w.group=QButtonGroup(w);w.nav=[]
    for label,idx in [('分析',0),('通道',5),('曲线',4)]:
        b=QToolButton();b.setText(label);b.setToolTip(w.pages.tabText(idx));b.setCheckable(True);b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon);b.setIconSize(QSize(21,21));b.setFixedSize(64,66);rail.addWidget(b);w.group.addButton(b,idx);w.nav.append(b)
    w.group.idClicked.connect(w.pages.setCurrentIndex)
    def changed(i):
        if i in (1,2,3):return
        w.group.button(i).setChecked(True);colors(w);w.bottom.setVisible(i==0);w.right.setVisible(i in (0,2));w.left.setVisible(i not in (1,5))
        if i==5:c.refresh(True)
    w.pages.currentChanged.connect(changed);w.nav[0].setChecked(True)
    w.props.setObjectName('properties');w.head.setObjectName('heading');c.count.setObjectName('online');w.pages.widget(0).findChildren(QPushButton)[0].setObjectName('primary')
    w.statusBar().showMessage('  BUSLENS    /    4.0 Beta2       ·       启动不连硬件       |       Ctrl+M  多通道      Ctrl+F  搜索      Ctrl+J  矩阵')

def colors(w):
    for b,path in zip(w.nav,[paths[k] for k in (0,1,2)]):b.setIcon(icon(path,('#81b4ff' if w.dark else '#2563da') if b.isChecked() else ('#a6bdd6' if w.dark else '#647892')))

def extra(w,dark):
    w.dark=dark;colors(w);blue='#8ab9ff' if dark else '#225fc8';soft='#203b62' if dark else '#e7f0ff';bg='#151d28' if dark else '#f0f4fa';green='#42d6ad' if dark else '#097c60'
    return f'''QToolBar#rail{{background:{bg};padding:5px;spacing:6px;}} QToolBar#rail QToolButton{{border-radius:7px;background:{bg};}} QToolBar#rail QToolButton:checked{{color:{blue};background:{soft};font-weight:bold;}} QToolBar#channelbar{{padding:5px;spacing:10px;}} QLabel#heading{{font-weight:bold;color:{blue};}} QLabel#online{{color:{green};font-weight:bold;}} QPushButton#primary{{background:#2867d8;color:white;padding:7px 14px;border:0;}} QPushButton#primary:hover{{background:#1a55be;}} QDockWidget::title{{font-weight:bold;padding:9px;}} QTableView{{gridline-color:{bg};}} QTreeView::item{{padding-left:3px;}} QMainWindow::separator{{background:{bg};width:5px;height:5px;}} QMainWindow::separator:hover{{background:{blue};}} QLabel#properties{{font-size:{[15,17,13][w.fontsize.currentIndex()]}px;}} QPushButton:disabled{{color:#8895a5;background:{bg};}} QStatusBar{{background:{bg};}}'''
