"""Compiled extraction for Intel and Motorola integer signals; simple multiplexing."""
from dataclasses import dataclass
from math import isfinite
import re

@dataclass(slots=True, frozen=True)
class Plan:
    little: bool
    shift: int
    mask: int
    sign: int
    bits: tuple[int,...]
    mux: int | None

    def extract(self, words):
        v = (words[self.little] >> self.shift) & self.mask
        return (v ^ self.sign) - self.sign


def compile_message(m):
    n = m['dlc'] * 8
    names, switch = set(), None
    for s in m['signals']:
        a, w, little, mux = s['start_bit'], s['length'], bool(s['byte_order']), s.get('mux')
        offset = a if little else a ^ 7
        if not 1 <= w <= 64 or a < 0 or offset + w > n or s['name'] in names:
            raise ValueError(f"{m['name']}.{s['name']} 位范围无效或信号重名")
        if not all(isfinite(s[k]) for k in ('factor','offset')):
            raise ValueError('非有限系数')
        names.add(s['name'])
        if mux == 'M':
            if switch is not None:
                raise ValueError('多个复用开关')
            switch = s
        elif mux and not re.fullmatch(r'm\d+',mux):
            raise ValueError('不支持的复用标签')
        bits = tuple(range(a,a+w)) if little else tuple((offset+i)^7 for i in range(w))
        s['plan'] = Plan(little, a if little else n-offset-w, (1<<w)-1,
                         (1<<(w-1)) if s['is_signed'] else 0, bits,
                         int(mux[1:]) if mux and mux!='M' else None)
    if switch is None and any(s.get('mux') for s in m['signals']):
        raise ValueError('缺少复用开关')
    m['switch']=switch
    return m


def decode_message(data,m):
    if len(data)!=m['dlc']:
        raise ValueError(f"长度不匹配：收到 {len(data)} B，定义 {m['dlc']} B")
    words=(int.from_bytes(data,'big'),int.from_bytes(data,'little'))
    switch=m['switch']
    selected=switch['plan'].extract(words) if switch else None
    rows=[]
    for s in m['signals']:
        plan=s['plan']
        if plan.mux is not None and plan.mux!=selected:
            continue
        v=plan.extract(words)
        rows.append((s,v,v if s['factor']==1 and not s['offset'] else v*s['factor']+s['offset']))
    return rows


def pack_message(m,values,base=None):
    from decimal import Decimal
    data=bytearray(bytes(m['dlc']) if base is None else base)
    if len(data)!=m['dlc']:
        raise ValueError('基准数据长度不匹配')
    left=set(values)
    def put(s):
        name=s['name']; p=s['plan']
        if name not in left:return
        if not s['factor']:raise ValueError('零系数')
        v=(Decimal(str(values[name]))-Decimal(str(s['offset'])))/Decimal(str(s['factor']))
        if not v.is_finite() or v!=int(v) or not -p.sign<=v<=p.mask-p.sign:
            raise ValueError(f'{name} 超界或无法精确表示')
        for i,b in enumerate(p.bits if p.little else reversed(p.bits)):
            mask=1<<(b%8)
            if (int(v)>>i)&1:data[b//8]|=mask
            else:data[b//8]&=~mask
        left.remove(name)
    if m['switch']:put(m['switch'])
    for s,_,_ in decode_message(data,m):put(s)
    if left:raise ValueError(f'未知或非当前复用分支：{sorted(left)}')
    return bytes(data)


def parse_input(text, current_id, length, radix=10):
    fields=text.strip().split()
    def mid(x):return int(x,16 if x.lower().startswith('0x') else radix)
    def payload(x):return bytes.fromhex(re.sub(r'(?i)0x|[,;:-]', ' ',x))
    try: data=payload(text)
    except ValueError:data=None
    if data is not None and len(data)==length:return mid(current_id),data
    if len(fields)>1 and (fields[0].lower().startswith('0x') or len(fields[0])>2):
        data=payload(' '.join(fields[1:]))
        if len(data)==length:return mid(fields[0]),data
    raise ValueError('请输入完整 HEX 数据，带 ID 时请加 0x 前缀')
