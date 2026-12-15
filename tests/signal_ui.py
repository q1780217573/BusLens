from beta import *
from ui.watch import Watch,Picker
from core.bindings import bind,Binding,Stream,Capture,source_db
from ui.signal_plot import envelope
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu
from PySide6.QtCore import QEvent
import traceback,hashlib,sys,time,random,copy
from pathlib import Path

def run(file=None,pics=None):
    errors=[];old=sys.excepthook
    def bad(*a):
        if len(errors)<2:traceback.print_exception(*a)
        errors.append(str(a[1]))
    sys.excepthook=bad
    HOME.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        td=Path(tmp);w=Desktop(td);w.setAttribute(Qt.WA_DontShowOnScreen);w.resize(1366,768);w.show();w.bus.timer.stop();w.engine.setAttribute(Qt.WA_DontShowOnScreen);w.engine.error=errors.append;w.engine.example();w.demo();w.bus.tick();QTest.qWait(210);watch=w.new(3).widget();graph=w.new(2).widget();db=w.bus.db;assert not watch.rows and not graph.rows
        dlg=Picker(watch,'CAN1',(532,False));dlg.setAttribute(Qt.WA_DontShowOnScreen);dlg.show();QTest.qWait(170);assert dlg.signals.topLevelItemCount()==7
        for i in (0,1,2):dlg.signals.topLevelItem(i).setCheckState(0,Qt.Checked)
        dlg.src.setCurrentText('CAN2');dlg.frames.setCurrentItem(dlg.nodes[291,False]);dlg.toggle(1);assert len(dlg.basket)==4;dlg.find.setText('车辆速度');dlg.refresh();assert list(dlg.nodes)==[(532,False)] and dlg.signals.topLevelItemCount()==1;dlg.find.setText('123');dlg.refresh();assert len(dlg.nodes)==2;dlg.find.clear();dlg.refresh();QTest.qWait(120)
        if pics:dlg.grab().save(str(pics/'选择器.png'))
        assert dlg.apply();assert len(watch.rows)==4;assert all(t.state(time.monotonic())=='等待数据' for t in watch.cap.items.values());dlg.close();watch.add([t.b for t in watch.cap.items.values()]);assert len(watch.rows)==4
        graph.add([t.b for t in watch.cap.items.values()]);k=next(iter(graph.cap.items));g=graph.cap.items[k];watch.grid.selectAll();watch.enable(False);assert not watch.cap.index;watch.enable(True,True);watch.grid.clearSelection();watch.grid.topLevelItem(0).setSelected(True);watch.move_rows(1);assert list(watch.rows)[1]==k
        graph.pause.click();pulse=[Frame(i/100,532,(1000 if i in (3,4,5) else 0).to_bytes(2,'little')+bytes(6)) for i in range(11)];w.bus.send('CAN1',pulse,db);assert len(g.points)==11 and [x for _,x in g.points]==[0,0,0,100,100,100,0,0,0,0,0];assert max(x for _,x in envelope(list(g.points),0,1,1))==100;graph.pause.click();assert g.state(time.monotonic()+1)=='超时';w.bus.send('CAN1',[Frame(3,532,b'')],db);assert g.status=='解析异常'
        start=time.time()-10
        for i in range(100):
            payload=(int(850+250*math.sin(i/12))).to_bytes(2,'little')+(int(1800+350*math.cos(i/16))).to_bytes(2,'little')+bytes([i//25,1,138,0]);w.bus.send('CAN1',[Frame(start+i*.10,532,payload,fd=True)],db)
        graph.parentWidget().setAttribute(Qt.WA_DontShowOnScreen);graph.parentWidget().setFloating(True);graph.parentWidget().resize(1150,520);graph.parentWidget().show()
        w.views['view3'].raise_();QTest.qWait(250);watch.render(True)
        if pics:w.grab().save(str(pics/'信号监控.png'))
        w.views['view4'].raise_();graph.span.setValue(10);QTest.qWait(260);graph.render(True)
        for mode in (0,1,2):
            graph.mode.setCurrentIndex(mode);QTest.qWait(100);assert graph.chart.lines
            if pics:graph.grab().save(str(pics/f'曲线{mode}.png'))
        graph.chart.cursors=[1.0,1.03];graph.cursor_text();assert '30.000' in graph.cursor.text();watch.dump(td/'watch.json');clone=w.new(3).widget();clone.restore_file(td/'watch.json');assert list(clone.rows)==list(watch.rows);assert not any(t.b.path for t in clone.cap.items.values());print('picker, search, pulse, save, edit PASS')
        sdb=td/'test.dbc';sdb.write_text(''.join(f'BO_ {aid} M{i}: 8 ECU\n SG_ Same : 0|8@1+ (1,0) [0|255] "V" ECU\n' for i,aid in enumerate([291,292,2147483939])),'utf8');library=parse_dbc(sdb)[0];s=Capture(w,True);w.bus.maps['X']=library
        for src in ('X','Y'):
            for key in library:
                for rx in [True,False]:s.add([bind(src,key,rx,library,library[key]['signals'][0])])
        for i,t in enumerate(s.items.values()):
            b=t.b;s.batch(b.src,[Frame(1,b.aid,bytes([i])*8,b.ext,rx=b.rx)],library)
        assert [list(t.points) for t in s.items.values()]==[[(1,i)] for i in range(12)];first=next(iter(s.items.values()));first.resolve(db);assert first.state(0)=='定义失效';first.resolve(library);assert first.state(0)=='等待数据'
        mux=db[769,False];sig=next(s for s in mux['signals'] if s.get('mux')=='m1');c=Capture(w,False);c.add([bind('CAN1',(769,False),True,db,sig)]);c.batch('CAN1',[Frame(1,769,bytes([2])+bytes(7))],db);assert next(iter(c.items.values())).status=='未激活';print('12 isolated, invalid DB and mux PASS')
        if file:
            sha=lambda:hashlib.sha256(file.read_bytes()).hexdigest();before=sha();assert w.engine.load(file);w.stop();p=Picker(clone,'回放 CH1');nframes=len(p.nodes);nsig=sum(len(a.fields) for a in p.nodes.values());assert nframes==len(w.engine.db) and nsig==sum(len(m['signals']) for m in w.engine.db.values());key,sig=next((k,s) for k,m in p.database.items() for s in m['signals'] if s['length']==512 and not s['is_signed']);p.find.setText(sig['name']);p.refresh();assert key in p.nodes;p.frames.setCurrentItem(p.nodes[key]);p.toggle(1);assert p.apply();t=next(x for x in clone.cap.items.values() if x.b.name==sig['name'] and x.b.aid==key[0]);assert t.sig['length']==512;w.bus.send('回放 CH1',[Frame(1,key[0],bytes([255])*64,ext=key[1],fd=True)],w.engine.db);clone.render(True);assert clone.rows[t.b.key].text(2)==str(2**512-1);assert sha()==before;print('DBC PASS',nframes,nsig,t.sig['length'])
        watchkeys=list(watch.rows);w.close();QApplication.processEvents();w2=Desktop(td);assert list(w2.views['view3'].widget().rows)==watchkeys;assert not w2.ch.sessions;w2.close();assert not errors,errors;sys.excepthook=old
    return True

if __name__=='__main__':
    app=QApplication([]);app.setStyle('Fusion');pics=ROOT.parents[1]/'图片/BusLens/V4.0.0';pics.mkdir(parents=True,exist_ok=True);run(Path(sys.argv[1]) if len(sys.argv)>1 else None,pics);print('WATCH PASS')
