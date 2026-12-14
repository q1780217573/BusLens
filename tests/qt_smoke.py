import os,unittest,tempfile
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication
from ui.workbench import Window
class QtChecks(unittest.TestCase):
    def test_workbench(self):
        root=Path(__file__).resolve().parents[1]
        app=QApplication.instance() or QApplication([])
        import shutil
        with tempfile.TemporaryDirectory(dir=root.parents[1]/'数据/BusLens') as temp:
            r=Path(temp);shutil.copytree(root/'样例',r/'样例');shutil.copy2(root/'app.ico',r)
            w=Window(r);w.example();w.show();app.processEvents();self.assertEqual(w.rows[0][2],100)
            w.edit.setChecked(True);w.bit(0,7);self.assertEqual(w.rows[0][1],1001)
            w.snapshot((1568,False),bytes(64));self.assertEqual(w.bits.rowCount(),64);self.assertEqual(len(w.rows),32)
            w.bottom.setFloating(True);app.processEvents();self.assertTrue(w.bottom.isFloating());w.standard()
            for i in [1,2,0]:w.theme.setCurrentIndex(i);app.processEvents()
            w.sender.snapshot();self.assertEqual(len(w.sender.frame.data),64);w.close();app.processEvents()
if __name__=='__main__':unittest.main()
