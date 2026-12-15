"""Exact finite decimal scaling. No division via decimal context, float or truncation."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction


def number(value):
    if isinstance(value,int):return value
    try:
        x=value if isinstance(value,Decimal) else Decimal(str(value).strip())
    except (InvalidOperation,ValueError):
        raise ValueError('需要十进制数值') from None
    if not x.is_finite() or len(x.as_tuple().digits)>2048 or abs(x.as_tuple().exponent)>1024:
        raise ValueError('非有限数值或超出支持的十进制长度')
    return x


def prepare(s):
    factor=number(s['factor']);offset=number(s['offset'])
    f=Fraction(factor);o=Fraction(offset)
    if not f:raise ValueError('缩放系数为零，无法反向组帧')
    places=max(0,*(-x.as_tuple().exponent if isinstance(x,Decimal) else 0 for x in (factor,offset)))
    base=10**places
    s['_scale']=(int(f*base),int(o*base),base,places)


def physical(s,raw):
    a,b,base,d=s['_scale']
    if a==base and b==0:return raw
    v=raw*a+b
    if not d or v%base==0:return v//base
    # Scientific string constructs the exact coefficient without context rounding.
    return Decimal(f'{v}e-{d}')


def raw_integer(s,value):
    a,b,base,_=s['_scale'];p=s['plan'];name=s['name']
    if isinstance(value,float) and (s['length']>53 or abs(value)>=2**53):
        raise ValueError(f'{name} 请使用整数字符串或精确十进制，不接受可能失真的浮点数')
    x=number(value)
    num,den=x.as_integer_ratio() if isinstance(x,Decimal) else (x,1)
    raw,rem=divmod(num*base-b*den,a*den)
    if rem:raise ValueError(f'{name} 无法按 DBC 步长精确表示')
    if not -p.sign<=raw<=p.mask-p.sign:raise ValueError(f"{name} 超出 {s['length']} bit 编码范围")
    return raw


def check_edit(s,value):
    x=number(value);lo,hi=s.get('min'),s.get('max')
    raw_integer(s,x)
    if lo is not None and hi is not None and lo<hi and not lo<=x<=hi:
        raise ValueError(f"{s['name']} 超出 DBC 物理范围 {lo} ~ {hi}，保留原值")
    return x


def text(x):
    if isinstance(x,Decimal):
        st=format(x,'f');return st.rstrip('0').rstrip('.') if '.' in st else st
    return str(x)


def hexraw(s,v):
    width=(s['length']+3)//4
    return '0x'+format(v & s['plan'].mask,f'0{width}X')


def raw_display(s,v):return hexraw(s,v) if s['length']>64 else str(v)


def details(s,v,x):
    h=hexraw(s,v)[2:];h=('0' if len(h)%2 else '')+h
    grouped='\n'.join(' '.join(h[j:j+2] for j in range(i,min(i+16,len(h)),2)) for i in range(0,len(h),16))
    return f"{s['name']} · {s['length']} bit · Raw HEX（高位在前）\n{grouped}\nRaw DEC: {v}\n物理值: {text(x)}"
