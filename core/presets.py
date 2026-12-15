"""User-selected bit timings; choosing a preset cannot enable transmit or open a bus."""
from dataclasses import replace
from .channels import Profile
from .pcan_config import BITRATE_PRESETS,DATA_BITRATE_PRESETS

NOMINAL=[(v,n) for v,n in BITRATE_PRESETS if v in (100000,125000,250000,500000,800000,1000000)]
DATA=list(reversed(DATA_BITRATE_PRESETS))
PRESETS=[('CAN FD · 500 k / 2 M · 81.25% / 80%  ★',500000,2000000),('CAN FD · 500 k / 4 M',500000,4000000),('CAN FD · 500 k / 5 M',500000,5000000),('CAN FD · 500 k / 8 M',500000,8000000),('CAN FD · 250 k / 1 M',250000,1000000),('CAN FD · 1 M / 2 M',1000000,2000000),('CAN FD · 1 M / 5 M',1000000,5000000),('经典 CAN · 125 k',125000,0),('经典 CAN · 250 k',250000,0),('经典 CAN · 500 k',500000,0),('经典 CAN · 1 M',1000000,0)]


def preset(p,index):
    title,nom,data=PRESETS[index]
    a=(nom,81.25 if data else 87.5,1,False,1,13,2)
    d=(data or 2000000,80.,1,False,4,7,2)
    if index==0:
        a=(500000,81.25,1,True,10,12,3)
        d=(2000000,80.,1,True,4,7,2)
    result=replace(p,fd=bool(data),clock=80000000,nominal=a,data=d)
    result.timing()
    return result


def describe(p):
    _,parts=p.timing();lines=[]
    for label,t in zip(('仲裁','数据'),parts):
        lines.append(f"{label}  {t['actual_bitrate']:,} bit/s  ·  SP {t['actual_sp']:g}%  ·  BRP {t['brp']}  ·  SEG1/2 {t['tseg1']}/{t['tseg2']}  ·  SJW {t['sjw']}")
    if p.fd:
        t=parts[1];lines.append(f"时钟 {p.clock//1000000} MHz  ·  数据采样时刻 {t['brp']*(1+t['tseg1'])} 个时钟周期（非 SSP 回读；不强制写入 SSP）")
    return '\n'.join(lines)
