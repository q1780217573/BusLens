from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import ast, unittest,random,timeit,statistics,json
from core.dbc import parse_dbc
from core.codec import compile_message,decode_message,pack_message,parse_input
from core.logs import read,convert,Frame
from core.monitor import Monitor,Recorder
ROOT=Path(__file__).resolve().parents[1]
S=ROOT/'样例';DB=parse_dbc(S/'工程验证.dbc')[0]
source=ast.parse((ROOT/'原版冻结/dbc_parser.py').read_text('utf-8-sig'))
source.body=[f for f in source.body if isinstance(f,ast.FunctionDef) and f.name in ('extract_raw','decode_message')]
old={};exec(compile(source,'baseline','exec'),old)
class Cases(unittest.TestCase):
    def temp(self):
        t=TemporaryDirectory(dir=ROOT.parents[1]/'数据/BusLens');self.addCleanup(t.cleanup);return Path(t.name)
    def test_keys(self):
        self.assertEqual(len(DB),5);s,v,p=decode_message(bytes([255])*8,DB[291,True])[0]
        self.assertEqual((s['enums'][v],s['comment'],s['min'],s['max']),('Invalid','扩展帧枚举',-128,127))
    def test_intel(self):
        m=DB[532,False];data=bytes.fromhex('E803DC0503018A2F');rows=decode_message(data,m)
        self.assertEqual([r[2] for r in rows],[100,1500,3,1,Decimal('13.8'),15,2]);self.assertEqual(m['cycle_ms'],10)
        self.assertEqual(pack_message(m,{'VehicleSpeed':50},data),bytes.fromhex('F401DC0503018A2F'))
    def test_motorola(self):
        m=DB[291,False];data=bytes.fromhex('FF E0')+bytes(6)
        self.assertEqual(decode_message(data,m)[0][1],-2);self.assertEqual(pack_message(m,{'Signed':-2}),data)
    def test_mux(self):
        m=DB[769,False];data=pack_message(m,{'Selector':2,'B':23});self.assertEqual([x[0]['name'] for x in decode_message(data,m)],['Selector','B'])
        with self.assertRaises(ValueError):pack_message(m,{'Selector':1,'B':23})
    def test_random(self):
        rng=random.Random(72)
        for i in range(12000):
            n=rng.choice([1,2,4,8,12,16,20,24,32,48,64]);w=rng.randint(1,min(64,8*n));a=rng.randint(0,n*8-w);le=i%2
            s=dict(name='x',length=w,start_bit=a if le else a^7,byte_order=le,is_signed=bool(i%4//2),factor=1,offset=0)
            m=compile_message(dict(name='r',dlc=n,signals=[s]));data=rng.randbytes(n);v=old['extract_raw'](data,s)
            self.assertEqual(decode_message(data,m)[0][1],v);self.assertEqual(pack_message(m,{'x':v},data),data)
    def test_paste(self):
        self.assertEqual(parse_input('E8 03','532',2),(532,b'\xe8\x03'));self.assertEqual(parse_input('0x214 E803','0',2),(532,b'\xe8\x03'))
    def test_invalid(self):
        with self.assertRaises(ValueError):decode_message(b'',DB[532,False])
        with self.assertRaises(ValueError):pack_message(DB[532,False],{'VehicleSpeed':-1})
    def test_logs(self):
        t=self.temp();src=S/'混合.trc'
        for ext in ('blf','trc','asc'):
            p=t/('a.'+ext);self.assertEqual(convert(src,p),3);rows=list(read(p));self.assertEqual([r.fd for r in rows],[False,True,True]);self.assertTrue(rows[1].ext and rows[1].brs and not rows[1].rx);self.assertAlmostEqual(rows[1].ts-rows[0].ts,.01,places=5)
            self.assertEqual(convert(p,t/(ext+'.trc')),3)
            with self.assertRaises(FileExistsError):convert(src,p)
    def test_trc_short(self):
        p=self.temp()/'s.trc';p.write_text('1 10.0 DT 123 Rx 2 01\n');dst=p.with_suffix('.blf')
        with self.assertRaises(ValueError):convert(p,dst)
        self.assertFalse(dst.exists())
    def test_same(self):
        with self.assertRaises(FileExistsError):convert(S/'混合.trc',S/'混合.trc')
    def test_monitor(self):
        m=Monitor(2)
        for ext,rx in [(True,True),(False,False),(False,True)]:m.feed(Frame(1,1,b'',ext,rx=rx))
        self.assertEqual(m.poll(True),{});self.assertEqual(len(m.poll()),3);self.assertEqual(len(m.recent),2);self.assertFalse(m.poll())
    def test_record_error(self):
        r=Recorder(lambda x:1/0);r.submit(Frame(0,0,b''));self.assertRaises(RuntimeError,r.close);self.assertEqual(r.failed,1)

if __name__=='__main__':
    m=DB[1568,False];data=bytes(range(64));res={}
    assert old['decode_message'](data,m)==decode_message(data,m)
    for name,fn in [('baseline',old['decode_message']),('v4',decode_message)]:res[name]=statistics.median(timeit.repeat(lambda:fn(data,m),number=2000,repeat=5))*500
    print('microseconds',res);unittest.main(verbosity=2)
