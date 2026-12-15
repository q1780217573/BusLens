"""Source-aware bindings and per-frame capture. No hardware ownership."""
from dataclasses import dataclass,asdict,field,fields
from collections import defaultdict,deque
from pathlib import Path
import hashlib,json,time,math,re
from core.dbc import parse_dbc
from core.codec import decode_message

COLORS=['#1476d4','#07936e','#db682f','#955cd4','#ce4074','#12a7c4','#a7810d','#6875cc']
MAX_ITEMS=2048
MAX_POINTS=30000


def fingerprint(db):
    if not db:return ''
    if not hasattr(db,'_binding_digest'):
        h=hashlib.sha256()
        for key,m in sorted(db.items()):
            h.update(repr((key,m['name'],m['dlc'],m.get('cycle_ms'))).encode())
            for s in m['signals']:
                h.update(repr(tuple(s.get(k) for k in ('name','mux','start_bit','length','byte_order','is_signed','factor','offset','unit','enums'))).encode())
        if hasattr(db,'__dict__'):db._binding_digest=h.hexdigest()
        else:return h.hexdigest()
    return db._binding_digest


def available_sources(w):
    sources=set(w.bus.sources)|{'回放 CH1','手动解析'}
    c=getattr(w,'ch',None)
    if c:sources.update(c.info);sources.update(c.sessions);sources.update(c.profiles)
    return sorted(sources,key=lambda s:(not s.startswith('PCAN_'),s.startswith('CAN'),s))


def source_db(w,src):
    if src in ('CAN1','CAN2','CAN3','CAN4'):return w.bus.db
    c=getattr(w,'ch',None)
    if c and src in c.sessions:
        db=c.sessions[src].db
        if db is not None:return db
    if c and src in c.profiles and c.profiles[src].dbc:
        return file_db(w,c.profiles[src].dbc)
    if src.startswith(('PCAN_','回放 CH')):return getattr(getattr(w,'engine',None),'db',{})
    return w.bus.maps.get(src) or getattr(getattr(w,'engine',None),'db',{})


def file_db(w,path):
    if not hasattr(w,'signal_files'):w.signal_files={}
    if path not in w.signal_files:
        try:w.signal_files[path]=parse_dbc(path)[0]
        except (OSError,ValueError,UnicodeError):w.signal_files[path]={}
    return w.signal_files[path]


@dataclass
class Binding:
    src:str
    aid:int
    ext:bool
    rx:bool
    name:str
    mux:str
    digest:str
    message:str
    unit:str=''
    path:str=''
    enabled:bool=True
    color:str='#1476d4'
    width:int=2
    group:str='默认'
    timeout:int=1000
    limits:list=field(default_factory=list)
    @property
    def key(self):return self.src,self.aid,self.ext,self.rx,self.name,self.mux,self.digest
    @property
    def frame(self):return self.src,self.aid,self.ext,self.rx
    @property
    def label(self):return f'0x{self.aid:X} '+('EXT' if self.ext else 'STD')
    @property
    def direction(self):return 'Rx' if self.rx else 'Tx'
    def dump(self,portable=False):
        out=asdict(self)
        if portable:out['path']=''
        return out
    @classmethod
    def load(cls,d,portable=False):
        if not isinstance(d,dict):raise ValueError('信号配置格式错误')
        d=dict(d)
        if portable:d['path']=''
        try:b=cls(**d)
        except TypeError:raise ValueError('缺失或未知的信号字段') from None
        if not all(isinstance(getattr(b,k),str) and len(getattr(b,k))<2048 for k in ('name','src','unit','path','mux','digest','color','group','message')):raise ValueError('文本无效')
        if not all(type(v) is bool for v in (b.ext,b.rx,b.enabled)) or not all(type(v) is int for v in (b.aid,b.width,b.timeout)):raise ValueError('标识或方向类型错误')
        if not (b.src and b.name and 0<=b.aid<=(0x1fffffff if b.ext else 2047) and 1<=b.width<=6 and 0<=b.timeout<=86400000 and re.fullmatch('#[a-fA-F0-9]{6}',b.color) and re.fullmatch('[0-9a-f]{64}',b.digest)):raise ValueError('信号参数超出范围')
        if not isinstance(b.limits,list) or (b.limits and not(len(b.limits)==2 and all(type(x) in (float,int) and math.isfinite(x) and abs(x)<=1e300 for x in b.limits) and b.limits[0]<b.limits[1])):raise ValueError('量程错误')
        return b


def bind(src,key,rx,db,s,path=''):
    m=db[key];cycle=m.get('cycle_ms') or 0
    return Binding(src,key[0],bool(key[1]),bool(rx),s['name'],s.get('mux') or '',fingerprint(db),m['name'],s.get('unit','') or '',str(path or ''),timeout=1000 if src in ('CAN1','CAN2','CAN3','CAN4','手动解析') or src.startswith('回放 CH') else min(86400000,max(100,cycle*5)) if cycle else 1000)


class Stream:
    def __init__(self,w,b,plot):
        self.w=w;self.b=b;self.plot=plot;self.points=deque(maxlen=MAX_POINTS);self.db=None;self.msg=None;self.sig=None;self.reset();self.resolve()
    def reset(self):
        self.points.clear();self.value=None;self.last=None;self.stamp=None;self.status='等待数据';self.count=0;self.evicted=0;self.frame=None
    def resolve(self,db=None):
        b=self.b
        if b.path:db=file_db(self.w,b.path)
        elif db is None:db=source_db(self.w,b.src)
        if self.db is db and self.db is not None:return
        self.db=db;self.sig=None;self.msg=None
        if db and fingerprint(db)==b.digest:
            self.msg=db.get((b.aid,b.ext))
            if self.msg:self.sig=next((s for s in self.msg['signals'] if s['name']==b.name and (s.get('mux') or '')==b.mux),None)
        if not self.sig:self.reset()
    def state(self,now):
        if not self.b.enabled:return '已禁用'
        if not self.sig:return '定义失效'
        if self.status=='正常' and self.b.timeout and self.last is not None and (now-self.last)*1000>self.b.timeout:return '超时'
        return self.status
    def put(self,f,rows,now):
        if self.b.src.startswith('PCAN_'):self.sample_session=getattr(getattr(self.w,'ch',None),'sessions',{}).get(self.b.src)
        self.last=now;self.frame=f;self.stamp=f.ts;self.value=None if rows is None else rows.get(self.b.name)
        if self.value is None:self.status='解析异常' if rows is None else '未激活';return
        self.status='正常';self.count+=1
        if self.plot:
            if self.points and self.points[-1][0]>f.ts:self.points.clear()
            if len(self.points)==self.points.maxlen:self.evicted+=1
            self.points.append((f.ts,self.value[2]))


class Capture:
    def __init__(self,w,plot):self.w=w;self.plot=plot;self.items={};self.index=defaultdict(list)
    def reindex(self):
        self.index.clear()
        if self.plot:
            budget=min(MAX_POINTS,300000//max(1,sum(t.b.enabled for t in self.items.values())))
            for t in self.items.values():
                if t.points.maxlen!=budget:
                    t.evicted+=max(0,len(t.points)-budget);t.points=deque(t.points,maxlen=budget)
        for t in self.items.values():
            if t.b.enabled:self.index[t.b.frame].append(t)
    def add(self,bindings,restore=False):
        pending={b.key:b for b in bindings if b.key not in self.items}
        if len(self.items)+len(pending)>MAX_ITEMS:raise ValueError('单视图最多 2048 个信号')
        for k,b in pending.items():
            if not restore and b.color==COLORS[0]:b.color=COLORS[len(self.items)%len(COLORS)]
            self.items[k]=Stream(self.w,b,self.plot)
        self.reindex();return len(pending)
    def batch(self,src,frames,db):
        now=time.monotonic();checked=set()
        for f in frames:
            group=self.index.get((src,f.aid,f.ext,f.rx))
            if not group:continue
            cache={}
            for t in group:
                if t not in checked:t.resolve(db);checked.add(t)
                if not t.sig:continue
                key=id(t.msg)
                if key not in cache:
                    try:cache[key]={s['name']:(s,v,x) for s,v,x in decode_message(f.data,t.msg)} if not f.remote else None
                    except (ValueError,KeyError,IndexError):cache[key]=None
                t.put(f,cache[key],now)
