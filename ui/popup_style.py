"""Native Qt popup highlighting; never change the parent combo's model or value."""
from PySide6.QtCore import QObject,QEvent,Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QMenu,QComboBox,QAbstractItemView,QStyledItemDelegate,QWidget


def colors(dark,contrast):
    if contrast:
        return ('#0d1722','#ffffff','#ffdc76','#101921','#98abc0') if dark else ('#ffffff','#09121a','#004c91','#ffffff','#757f89')
    return ('#172432','#e1ecfa','#2563ad','#ffffff','#8da1b7') if dark else ('#ffffff','#19364d','#b5d9ff','#082d55','#77828c')


class PopupStyle(QObject):
    def __init__(self,display):
        super().__init__(display);self.display=display;display.app.installEventFilter(self)

    def eventFilter(self,obj,event):
        if event.type()!=QEvent.Show or not isinstance(obj,(QMenu,QAbstractItemView)):return False
        menu=isinstance(obj,QMenu);owner=obj.parentWidget()
        if not menu:
            while owner is not None and not isinstance(owner,QComboBox) and not isinstance(owner,(QMenu,)):
                if owner.isWindow() and not (owner.windowFlags() & Qt.Popup):return False
                owner=owner.parentWidget()
            if not isinstance(owner,QComboBox) or owner.view()!=obj:return False
        # Resolve the effective theme of the owner, including independently themed windows.
        dark=self.display.ini.value('dark',False,type=bool)
        w=owner
        while w is not None:
            if isinstance(getattr(w,'dark',None),bool):dark=w.dark;break
            w=w.parentWidget()
        screen=owner.screen() if owner else obj.screen();high=self.display.prefs(screen)['contrast']
        bg,fg,sel,ink,muted=colors(dark,high)
        if menu:
            css=f'''QMenu {{background-color:{bg};color:{fg};border:1px solid {muted};padding:2px;}}
            QMenu::item {{padding:5px 27px;background-color:transparent;color:{fg};}}
            QMenu::item:selected:enabled {{background-color:{sel};color:{ink};}}
            QMenu::item:disabled {{color:{muted};background-color:transparent;}}
            QMenu::separator {{height:1px;background-color:{muted};margin:4px 6px;}}'''
        else:
            if not hasattr(obj,'_buslens_delegate'):
                obj._buslens_delegate=QStyledItemDelegate(obj);owner.setItemDelegate(obj._buslens_delegate)
            css=f'''QAbstractItemView {{background-color:{bg};color:{fg};outline:0;selection-background-color:{sel};selection-color:{ink};}}
            QAbstractItemView::item {{padding:3px 6px;color:{fg};background-color:{bg};}}
            QAbstractItemView::item:selected:enabled {{background-color:{sel};color:{ink};}}
            QAbstractItemView::item:disabled {{background-color:{bg};color:{muted};}}'''
        # Reuse the same rules on repeated opens instead of stacking stylesheets.
        if obj.styleSheet()!=css:obj.setStyleSheet(css)
        return False
