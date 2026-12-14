"""BusLens 4 alpha, standalone offline workbench. No hardware imports."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    if len(sys.argv)>1 and sys.argv[1] in ('decode','convert'):
        import argparse
        p=argparse.ArgumentParser();p.add_argument('action');p.add_argument('source');p.add_argument('value');p.add_argument('hex',nargs='?');p.add_argument('--ext',action='store_true');a=p.parse_args()
        if a.action=='convert':
            from core.logs import convert
            print('已回读核验帧数:',convert(a.source,a.value));return
        from core.dbc import parse_dbc
        from core.codec import decode_message
        msg=parse_dbc(a.source)[0][int(a.value,0),a.ext]
        for s,v,x in decode_message(bytes.fromhex(a.hex or ''),msg):print(s['name'],v,x,s['unit'],s['enums'].get(v,''))
        return
    try:
        from PySide6.QtWidgets import QApplication
    except ModuleNotFoundError:
        print('缺少 PySide6。未自动安装。请使用已授权的项目环境，或使用 decode / convert 命令。');return 2
    from ui.workbench import Window
    from PySide6.QtCore import Qt
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app=QApplication(sys.argv)
    if '--self-test' not in sys.argv:
        from beta import Desktop
        app.setStyle('Fusion')
        if '--check-beta' in sys.argv:
            from PySide6.QtCore import Qt
            from PySide6.QtTest import QTest
            import tempfile
            from beta import HOME,Sender
            HOME.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=HOME) as td:
                w=Desktop(Path(td));w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.demo();w.bus.tick();QTest.qWait(220);a,b=[d.widget() for d in w.views.values()]
                if not a.count or not b.nodes or w.ch.sessions:return 21
                w.engine.example();t=Sender(w,True).tabs.currentWidget()
                if not t.keys:return 22
                from can.interfaces.pcan import basic
                if not basic.PCAN_CHANNEL_NAMES:return 23
                w.close();return 0
        w=Desktop();w.show();return app.exec()
    w=Window(ROOT)
    if '--self-test' in sys.argv:
        from PySide6.QtCore import Qt
        w.setAttribute(Qt.WA_DontShowOnScreen);w.show();w.example();app.processEvents()
        if len(w.rows)!=7 or w.rows[0][2]!=100:return 3
        w.edit.setChecked(True);w.bit(0,7)
        if w.rows[0][1]!=1001:return 4
        from core.logs import read
        if len(list(read(ROOT/'样例/混合.trc')))!=3:return 5
        import tempfile
        from core.logs import convert
        with tempfile.TemporaryDirectory(dir=Path(sys.executable).parent if getattr(sys,'frozen',False) else ROOT) as td:
            for ext in ['blf','trc','asc']:
                if convert(ROOT/'样例/混合.trc',Path(td)/('check.'+ext))!=3:return 6
        w.sender.snapshot()
        if w.sender.frame.data!=w.data or w.channels.choose.count():return 7
        from can.interfaces.pcan import basic
        if not basic.PCAN_CHANNEL_NAMES:return 8
        w.run_job(ROOT/'样例/混合.trc')
        if not w.job.wait(5000):return 10
        app.processEvents();w.loggrid.selectRow(0);app.processEvents()
        if not(w.table.isVisible() and w.loggrid.isVisible() and len(w.rows)==7):return 11
        w.tree.expandAll();w.pick(w.tree.topLevelItem(0).child(0),0)
        if w.current!=(532,False) or w.loggrid.currentIndex().row()!=0:return 12
        
        for dlg in w.tools.windows.values():dlg.setAttribute(Qt.WA_DontShowOnScreen)
        for k in ('raw','replay','uds','dbc'):
            dlg=w.tools.open(k);app.processEvents()
            if not dlg.isVisible() or dlg.isModal():return 15
        w.tools.diag.tree.setCurrentItem(w.tools.diag.items_by_code[34]);w.tools.diag.add()
        if len(w.tools.diag.queue)!=1:return 16
        w.tools.open('dbc');w.sender.snapshot();app.processEvents()
        if not w.tools.windows["dbc"].body.messages.isVisible() or w.sender.send.isEnabled() or not w.sender.frame:return 13
        with tempfile.TemporaryDirectory(dir=Path(sys.executable).parent if getattr(sys,'frozen',False) else ROOT) as td:
            file=Path(td)/'status.trc';file.write_text('1 1 ST Rx 00 00 00 08\n2 2 DT 0200 Rx 1 01\n')
            from ui.widgets import Job
            check=Job(file,query='200');res=[];check.result.connect(res.append);check.start();check.wait(3000);app.processEvents()
            if not res or len(res[0][0])!=1 or len(check.events)!=1:return 14
        w.hide();return 0
    w.show();return app.exec()
if __name__=='__main__':sys.exit(main())
