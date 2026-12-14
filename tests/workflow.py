import sys,os,random,math,tempfile,shutil,time
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData,QPoint,QPointF,QUrl,Qt
from PySide6.QtGui import QDragEnterEvent,QDropEvent
from PySide6.QtTest import QTest
from ui.workbench import Window
from core.logs import Frame,write_trc
from core.dbc import parse_dbc
from core.codec import decode_message
import cantools
p=Path(sys.argv[1]);db=parse_dbc(p)[0];lib=cantools.database.load_file(p,encoding='gb18030',strict=False);rng=random.Random(258);total=0
for ref in lib.messages:
    key=ref.frame_id,ref.is_extended_frame;m=db[key];assert len(m['signals'])==len(ref.signals) and m['dlc']==ref.length
    for n in range(20):
        data=rng.randbytes(ref.length);rows=decode_message(data,m);actual={s['name']:v for s,_,v in rows};want=ref.decode(data,decode_choices=False)
        assert actual.keys()==want.keys() and all(math.isclose(actual[k],v,abs_tol=1e-9) for k,v in want.items()),(key,n)
        total+=len(rows)
print('DBC',len(db),'signals',sum(len(m['signals']) for m in db.values()),'comparisons',total)
app=QApplication([]);root=Path.cwd();out=root.parents[1]/'数据/BusLens';errors=[];sys.excepthook=lambda cls,e,tb:(sys.__excepthook__(cls,e,tb),errors.append(str(e)))
with tempfile.TemporaryDirectory(dir=out) as temp:
    r=Path(temp);shutil.copytree(root/'样例',r/'样例');shutil.copy2(root/'app.ico',r)
    f=r/'模拟.trc';write_trc(f,[Frame(1.,532,bytes(64),fd=True),Frame(1.02,532,bytes([1])*64,fd=True),Frame(1.03,1613,bytes(8)),Frame(1.04,2047,bytes(8))])
    w=Window(r);w.error=errors.append;w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.workspace.write=lambda x:copied.append(x);copied=[];app.processEvents()
    def drop(widget,*paths):
        mime=QMimeData();mime.setUrls([QUrl.fromLocalFile(str(x)) for x in paths]);args=(Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
        for event in (QDragEnterEvent(QPoint(2,2),*args),QDropEvent(QPointF(2,2),*args)):
            QApplication.sendEvent(widget,event);assert event.isAccepted(),(widget,event.type(),errors)
        QTest.qWait(60)
        if w.job:assert w.job.wait(5000)
        app.processEvents();assert not errors,errors
    drop(w.payload,f,p);assert len(w.rows)==35 and w.current==(532,False),(len(w.rows),w.current,errors)
    w.loggrid.setFocus();QTest.keyClick(w.loggrid,Qt.Key_Down);assert w.data==bytes([1])*64
    ix=w.loggrid.store.index(1,0);QTest.mouseDClick(w.loggrid.viewport(),Qt.LeftButton,pos=w.loggrid.visualRect(ix).center());app.processEvents()
    w.tree.expandAll();parent=next(w.tree.topLevelItem(i) for i in range(21) if w.tree.topLevelItem(i).data(0,Qt.UserRole)[0][0]==532)
    for item in [parent.child(23),w.tree.topLevelItem(0).child(0)]:
        w.tree.scrollToItem(item);app.processEvents();QTest.mouseClick(w.tree.viewport(),Qt.LeftButton,pos=w.tree.visualItemRect(item).center());QTest.keyClick(w.tree,Qt.Key_C,Qt.ControlModifier);assert copied[-1]==item.text(0)
        print('state',w.current,w.data[:2],w.loggrid.currentIndex().row(),w.loggrid.isVisible(),w.table.isVisible(),w.sel,errors)
        assert w.current==(532,False) and w.data==bytes([1])*64 and w.loggrid.currentIndex().row()==1 and w.loggrid.isVisible() and w.table.isVisible()
    assert w.sel==23,w.sel;QTest.keyClick(w.table,Qt.Key_C,Qt.ControlModifier);assert copied[-1]==w.rows[23][0]['name']
    w.loggrid.selectRow(2);assert not w.rows and w.current==(1613,False)
    w.loggrid.selectRow(3);assert not w.rows and w.current is None
    drop(w.loggrid.viewport(),p);drop(w.tree.viewport(),f);assert len(w.rows)==35
    drop(w.table.viewport(),r/'样例/混合.trc',r/'样例/工程验证.dbc');assert len(w.rows)==7
    w.theme.setCurrentIndex(1);app.processEvents();assert w.grab().save(str(root.parents[1]/'图片/BusLens/Alpha5合并工作台.png'))
    w.close();app.processEvents();assert not errors,errors;print('drop, Ctrl+C dispatch, double click, tree retention, no match, layout OK')


