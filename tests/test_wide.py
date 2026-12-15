from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal,localcontext
from fractions import Fraction
import unittest
from core.dbc import parse_dbc
from core.codec import decode_message,pack_message
from core.precision import text

class Wide(unittest.TestCase):
    def setUp(self):
        home=Path(__file__).resolve().parents[2].parent/'数据/临时/BusLens宽信号测试'
        home.mkdir(exist_ok=True,parents=True);td=TemporaryDirectory(dir=home);self.addCleanup(td.cleanup);self.file=Path(td.name)/'样本.dbc'
    def load(self,lines,compat=False):
        self.file.write_text('BO_ 1 Good: 8 ECU\n SG_ A : 0|64@1+ (1,0) [0|0] "" ECU\n'+lines,'utf8')
        return parse_dbc(self.file,compatible=compat)[0]
    def test_isolation(self):
        for s,error in [(' SG_ X : 7|513@0+', '位长'),(' SG_ X : 6|512@0+', '边界'),(' SG_ X : 6|0@0+', '位长'),(' SG_ X : error', '语法')]:
            line='BO_ 2 Bad: 64 ECU\n'+s+' (1,0) [0|0] "" ECU'
            with self.assertRaisesRegex(ValueError,'第 4 行.*'+error):self.load(line)
            db=self.load(line,True);self.assertEqual(list(db),[(1,False)]);self.assertEqual(db.blocked,{(2,False)})
    def test_duplicate(self):
        line='BO_ 2 Bad: 8 ECU\n'+2*' SG_ Same : 0|1@1+ (1,0) [0|1] "" ECU\n'
        with self.assertRaisesRegex(ValueError,'第 5 行.*重名'):self.load(line)
        self.assertNotIn((2,False),self.load(line,True))
    def test_large_decimal(self):
        m=self.load('BO_ 2 B: 64 ECU\n SG_ X : 7|512@0+ (0.123456789012345678901234567891,-0.03) [0|0] "" ECU')[2,False]
        with localcontext() as ctx:
            ctx.prec=3
            for raw in [0,1,2**512-2,2**512-1]:
                b=raw.to_bytes(64,'big');s,v,x=decode_message(b,m)[0];self.assertEqual(v,raw);self.assertEqual(Fraction(x),raw*Fraction('0.123456789012345678901234567891')-Fraction('0.03'));self.assertEqual(pack_message(m,{'X':text(x)}),b)
    def test_bad_values(self):
        m=self.load('')[1,False]
        for x in ['NaN','Infinity','-1','1.0000000000000000000000000000000001',str(2**64),1e19]:
            with self.assertRaises(ValueError):pack_message(m,{'A':x})
    def test_mux(self):
        m=self.load('BO_ 2 B: 64 ECU\n SG_ M M : 0|8@1+ (1,0) [0|0] "" ECU\n SG_ A m1 : 8|504@1+ (1,0) [0|0] "" ECU\n SG_ B m2 : 15|504@0+ (1,0) [0|0] "" ECU')[2,False]
        b=bytes(range(1,65));self.assertEqual(pack_message(m,{'M':1,'A':int.from_bytes(b[1:],'little')}),b)
        with self.assertRaises(ValueError):pack_message(m,{'M':2,'A':1})
