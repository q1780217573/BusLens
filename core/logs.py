"""Streaming log adapters. Times in seconds; TRC bus numbers start at 1."""
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from math import isfinite
import can

@dataclass(frozen=True,slots=True)
class Frame:
    ts:float
    aid:int
    data:bytes
    ext:bool=False
    fd:bool=False
    rx:bool=True
    brs:bool=False
    esi:bool=False
    channel:int=0
    remote:bool=False
    dlc:int|None=None

    @property
    def key(self):return self.channel,self.aid,self.ext,self.rx
    def __post_init__(self):
        if self.dlc is None:object.__setattr__(self,'dlc',len(self.data))
        if not isfinite(self.ts) or self.channel<0 or not 0<=self.aid<=(0x1fffffff if self.ext else 2047):raise ValueError('非法时间/通道/ID')
        if self.remote and (self.fd or self.data) or not self.remote and self.dlc!=len(self.data):raise ValueError('数据长度不符')
        if self.dlc not in (*range(9),12,16,20,24,32,48,64) or not self.fd and (self.dlc>8 or self.brs or self.esi):raise ValueError('帧型或长度无效')
    def message(self):
        return can.Message(timestamp=self.ts,arbitration_id=self.aid,data=self.data,is_extended_id=self.ext,is_fd=self.fd,is_rx=self.rx,bitrate_switch=self.brs,error_state_indicator=self.esi,channel=self.channel,is_remote_frame=self.remote,dlc=self.dlc,check=True)
    @classmethod
    def from_can(cls,m):
        if m.is_error_frame:raise ValueError('暂不支持错误帧')
        return cls(m.timestamp,m.arbitration_id,bytes(m.data),m.is_extended_id,m.is_fd,m.is_rx,m.bitrate_switch,m.error_state_indicator,int(m.channel or 0),m.is_remote_frame,m.dlc)

TYPES={'DT':(False,False,False),'FD':(True,False,False),'FB':(True,True,False),'FE':(True,True,True),'BI':(True,False,True)}

def read_trc(path,events=None):
    cols='N O T I d l D'.split();start=0.;legacy=False
    with open(path,encoding='utf-8-sig',errors='replace') as f:
        for no,line in enumerate(f,1):
            line=line.strip()
            if line.startswith(';$COLUMNS='):cols=line.split('=',1)[1].split(',')
            if line.startswith(';$STARTTIME='):
                days=float(line.split('=',1)[1]);start=(days-25569)*86400 if days else 0.
            if line.startswith('; PCAN-View TRC 转换输出'):legacy=True
            if not line or line.startswith(';'):continue
            try:
                r=dict(zip(cols,line.split(maxsplit=len(cols)-1)))
                typ=r['T']
                if typ=='ST':
                    # PEAK status records omit ID and length. Never treat direction as ID.
                    if events is None:raise ValueError('含 ST 状态事件，不支持无损转换；请保留原件')
                    events.append((no,line));continue
                ident=r['I'];ext=len(ident)>4 or int(ident,16)>2047
                if legacy and typ=='FB':raise ValueError('旧版 FB 标记歧义，无法可靠恢复帧类型')
                remote=typ=='RR';fd,brs,esi=TYPES['DT' if remote else typ]
                length=int(r['l']) if 'l' in r else can.util.dlc2len(int(r['L']))
                if r['d'] not in ('Rx','Tx'):raise ValueError('方向无效')
                yield Frame(start+float(r['O'])/1000,int(ident,16),b'' if remote else bytes.fromhex(r.get('D','')),ext,fd,r['d']=='Rx',brs,esi,int(r.get('B',1))-1,remote,length)
            except (KeyError,ValueError) as e:raise ValueError(f'TRC 第 {no} 行：{e}') from e


def read(path,events=None):
    suffix=Path(path).suffix.lower()
    if suffix=='.trc':yield from read_trc(path,events);return
    if suffix not in ('.asc','.blf'):raise ValueError('只支持 TRC 2.x / ASC / BLF')
    with can.LogReader(str(path)) as reader:
        for m in reader:yield Frame.from_can(m)


def write_trc(path,frames):
    with path.open('x',encoding='ascii') as f:
        start=None
        for n,a in enumerate(frames,1):
            if start is None:
                start=a.ts if a.ts>1e8 else 0.
                f.write(f';$FILEVERSION=2.1\n;$STARTTIME={25569+start/86400:.12f}\n;$COLUMNS=N,O,T,B,I,d,R,l,D\n')
            typ='RR' if a.remote else next(k for k,v in TYPES.items() if v==(a.fd,a.brs,a.esi))
            ident=f'{a.aid:08X}' if a.ext else f'{a.aid:04X}'
            f.write(f"{n} {(a.ts-start)*1000:.6f} {typ} {a.channel+1} {ident} {'Rx' if a.rx else 'Tx'} - {a.dlc} {a.data.hex(' ').upper()}\n")


def convert(source,target,progress=None):
    src,dst=map(lambda p:Path(p).resolve(),(source,target))
    if src==dst or dst.exists():raise FileExistsError('禁止同路径或覆盖已有文件')
    if dst.suffix.lower() not in ('.asc','.blf','.trc'):raise ValueError('输出类型不支持')
    tmp=dst.with_name(uuid4().hex+dst.suffix.lower());count=0
    def stream():
        nonlocal count
        for a in read(src):
            count+=1
            if progress and count%4096==0:progress(count)
            yield a
    try:
        if tmp.suffix=='.trc':write_trc(tmp,stream())
        else:
            with can.Logger(str(tmp)) as w:
                for a in stream():w.on_message_received(a.message())
        if not count:raise ValueError('没有有效帧')
        from itertools import zip_longest
        first=None
        for i,(a,b) in enumerate(zip_longest(read(src),read(tmp)),1):
            if a is None or b is None:raise ValueError(f'第 {i} 帧数量不一致')
            if first is None:first=a.ts,b.ts
            if (a.key,a.data,a.fd,a.brs,a.esi,a.remote,a.dlc)!=(b.key,b.data,b.fd,b.brs,b.esi,b.remote,b.dlc) or abs((a.ts-first[0])-(b.ts-first[1]))>0.000003:
                raise ValueError(f'第 {i} 帧属性或相对时间丢失，未发布')
        import os
        os.link(tmp,dst)
        return count
    finally:tmp.unlink(missing_ok=True)
