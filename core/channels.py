"""PCAN sessions with explicit single-shot TX. Importing this module does not enumerate or open devices."""
from dataclasses import dataclass, field, replace
from threading import Event, Thread
from collections import deque
from queue import Queue, Empty, Full
import time
import can
from .pcan_config import CanConfig
from .pcan_api import basic_api,describe_error
from .logs import Frame
from .dbc import parse_dbc

@dataclass
class Profile:
    channel:str='PCAN_PCIBUS1'
    alias:str=''
    fd:bool=False
    passive:bool=True
    clock:int=80000000
    nominal:tuple=(500000,87.5,1,False,1,13,2)
    data:tuple=(2000000,75.,1,False,2,14,5)
    dbc:str=''

    def timing(self):
        cfg=CanConfig();cfg.frame_mode='fd' if self.fd else 'classic';cfg.f_clock=self.clock
        if self.clock not in (20000000,24000000,30000000,40000000,60000000,80000000):raise ValueError('时钟不支持')
        fields=('bitrate','sample_point','sjw','manual','brp','seg1','seg2')
        for prefix,values in [('nom_',self.nominal),('data_',self.data)]:
            for k,v in zip(fields,values,strict=True):setattr(cfg,prefix+k,v)
        nom,data=cfg.recompute()
        if cfg.problems():raise ValueError('；'.join(cfg.problems()))
        def parts(t,v):
            if t['sjw']!=v[2] or v[2]>t['tseg2']:raise ValueError('SJW 超出有效范围')
            return [t[k] for k in ('brp','tseg1','tseg2','sjw')]
        a=parts(nom,self.nominal)
        if self.fd:
            timing=can.BitTimingFd(self.clock,*a,*parts(data,self.data))
            if timing.nom_bitrate>timing.data_bitrate:raise ValueError('数据段速率低于仲裁段')
        else:timing=can.BitTiming(8000000,*a)
        return timing,[x for x in (nom,data) if x]

def available():
    from can.interfaces.pcan import basic as b
    api=basic_api();rc,entries=api.GetValue(b.PCAN_NONEBUS,b.PCAN_ATTACHED_CHANNELS)
    if rc:raise OSError(describe_error(api,rc,'枚举通道'))
    names={v.value:k for k,v in b.PCAN_CHANNEL_NAMES.items()}
    return [(names[e.channel_handle],e.channel_condition,bool(e.device_features & b.FEATURE_FD_CAPABLE)) for e in entries if e.channel_handle in names]

class Device:
    def __init__(self,p,driver=None):
        from can.interfaces.pcan import basic as b
        timing,_=p.timing();self.b=b;self.fd=p.fd;self.api=driver or basic_api();self.h=b.PCAN_CHANNEL_NAMES[p.channel]
        self.warning='';self.events=0;self.drops=0;self.last_event='';self.opened=False;self.stage='通道查询'
        def call(stage,method,*args):
            self.stage=stage
            try:return method(*args)
            except Exception as e:raise OSError(f'{stage} · {type(e).__name__} · {e}') from e
        def check(rc,what):
            if rc:raise OSError(describe_error(self.api,rc,what))
        rc,state=call('查询通道',self.api.GetValue,self.h,b.PCAN_CHANNEL_CONDITION);check(rc,'通道查询')
        if state!=b.PCAN_CHANNEL_AVAILABLE:raise OSError('通道查询 · 状态 '+str(state)+' · '+{0:'未检测到该设备',2:'其他客户端占用',3:'PCAN-View 已打开'}.get(state,'通道不可用')+'；未自动接管')
        if p.fd:
            rc,features=call('查询 FD 能力',self.api.GetValue,self.h,b.PCAN_CHANNEL_FEATURES);check(rc,'FD 能力查询')
            if not features & b.FEATURE_FD_CAPABLE:raise OSError('不支持 FD')
        check(call('设置监听模式',self.api.SetValue,self.h,b.PCAN_LISTEN_ONLY,int(p.passive)),'设置工作模式')
        if p.fd:
            text=','.join(f'{k}={v}' for k,v in dict(timing).items());rc=call('InitializeFD',self.api.InitializeFD,self.h,text.encode('ascii'))
        else:rc=call('Initialize',self.api.Initialize,self.h,b.TPCANBaudrate((timing.btr0<<8)|timing.btr1))
        if rc:
            if rc==getattr(b,'PCAN_ERROR_CAUTION',-1):
                cleanup=self.api.Uninitialize(self.h)
                if cleanup:raise OSError(describe_error(self.api,rc,'初始化')+'；'+describe_error(self.api,cleanup,'释放失败'))
            check(rc,'InitializeFD' if p.fd else 'Initialize')
        try:
            self.opened=True
            rc,value=call('回读工作模式',self.api.GetValue,self.h,b.PCAN_LISTEN_ONLY);check(rc,'回读工作模式')
            if value!=int(p.passive):raise OSError('工作模式回读不一致')
        except Exception as exc:
            try:self.close()
            except Exception as close_error:raise OSError(f'{exc}；{close_error}') from exc
            raise
        self.anchor=None;self.passive=p.passive
    def read(self,index):
        b=self.b;rc,a,t=(self.api.ReadFD if self.fd else self.api.Read)(self.h)
        stage='ReadFD' if self.fd else 'Read'
        if rc==b.PCAN_ERROR_QRCVEMPTY:return None
        # Warning/status events are not CAN payload. Unknown faults and bus-off are fatal.
        transient=(b.PCAN_ERROR_BUSLIGHT|b.PCAN_ERROR_BUSHEAVY|b.PCAN_ERROR_BUSPASSIVE|b.PCAN_ERROR_OVERRUN|b.PCAN_ERROR_QOVERRUN)
        if rc:
            if rc & ~(transient|b.PCAN_ERROR_QRCVEMPTY):raise OSError(describe_error(self.api,rc,stage))
            if rc & (b.PCAN_ERROR_OVERRUN|b.PCAN_ERROR_QOVERRUN):self.drops+=1
            self.events+=1
            if getattr(self,'warncode',None)!=rc:self.last_event=describe_error(self.api,rc,stage);self.warncode=rc
            self.warning=self.last_event;return None
        flags=a.MSGTYPE
        if flags & b.PCAN_MESSAGE_STATUS.value:
            st=int.from_bytes(bytes(a.DATA[:4]),'big')
            if st & b.PCAN_ERROR_BUSOFF or st & ~transient:raise OSError(describe_error(self.api,st,stage+' 状态帧'))
            if st & (b.PCAN_ERROR_OVERRUN|b.PCAN_ERROR_QOVERRUN):self.drops+=1
            self.events+=1;self.warncode=None;self.last_event=describe_error(self.api,st,stage+' 状态帧') if st else '总线状态恢复';self.warning=self.last_event if st else '';return None
        if flags & b.PCAN_MESSAGE_ERRFRAME.value:
            self.events+=1;self.warncode=None;self.warning=self.last_event=stage+' · 收到错误帧，请检查位时序和接线';return None
        self.warning=''
        ts=int(getattr(t,'value',t))/1e6 if self.fd else (t.millis_overflow*2**32+t.millis)/1000+t.micros/1e6
        if self.anchor is None:self.anchor=time.time()-ts
        flags=a.MSGTYPE;remote=bool(flags&1);length=can.util.dlc2len(a.DLC) if self.fd else a.LEN
        return Frame(self.anchor+ts,a.ID,b'' if remote else bytes(a.DATA[:length]),bool(flags&2),bool(flags&4),not bool(flags&32),bool(flags&8),bool(flags&16),index,remote,length)
    def write_one(self,f):
        if self.passive or f.rx or f.remote or (f.fd and not self.fd):raise ValueError('通道模式不允许发送')
        b=self.b;msg=b.TPCANMsgFD() if self.fd else b.TPCANMsg()
        msg.ID=f.aid;msg.MSGTYPE=(2 if f.ext else 0)|(4 if f.fd else 0)|(8 if f.brs else 0)
        if self.fd:msg.DLC=can.util.len2dlc(len(f.data))
        else:msg.LEN=len(f.data)
        for j,v in enumerate(f.data):msg.DATA[j]=v
        rc=(self.api.WriteFD if self.fd else self.api.Write)(self.h,msg)
        if rc:raise OSError(f'驱动拒绝 0x{rc:X}')
    def close(self):
        if not self.opened:return
        rc=self.api.Uninitialize(self.h)
        if rc:raise OSError(describe_error(self.api,rc,'释放通道'))
        self.opened=False

class Session:
    def __init__(self,p,index,factory=Device):
        p.timing();self.p=p;self.index=index;self.factory=factory;self.db=parse_dbc(p.dbc)[0] if p.dbc else None
        self.pending=Queue(64);self.listener=None;self.owner=None;self.done=Event();self.queue=Queue(20000);self.error='';self.rx=self.lost=0;self.ready=False
        self.phase='等待初始化';self.warning='';self.last_event='';self.events=0;self.driver_overruns=0;self.ever_ready=False;self.release_error=False
        self.worker=Thread(target=self.run,daemon=True)
    def run(self):
        dev=None
        try:
            self.phase='初始化';dev=self.factory(self.p)
            self.phase='已初始化 · 等待数据';self.ever_ready=True;self.ready=True
            while not self.done.is_set():
                try:frame,deadline,receipt,cancel=self.pending.get_nowait()
                except Empty:pass
                else:
                    try:
                        if self.done.is_set() or cancel.is_set() or time.monotonic()>deadline:raise RuntimeError('请求超时或通道已关闭')
                        dev.write_one(frame);receipt.put(None)
                        self.publish(replace(frame,ts=time.time(),channel=self.index))
                    except Exception as exc:receipt.put(str(exc))
                f=dev.read(self.index)
                if isinstance(dev,Device):
                    self.warning=dev.warning;self.events=dev.events;self.last_event=dev.last_event;self.driver_overruns=dev.drops
                if f is not None:self.phase='接收中' 
                if f is None:self.done.wait(.001);continue
                if f.rx:
                    self.rx+=1;self.publish(f)
                    listener=self.listener
                    if listener:listener(f)
        except Exception as exc:
            self.phase='接收失败' if self.ever_ready else '初始化失败'
            self.error=f'{self.phase} · {type(exc).__name__} · {exc}'
            if '释放失败' in self.error:self.release_error=True 
        finally:
            self.ready=False
            if dev:
                try:dev.close()
                except Exception as exc:self.release_error=True;self.error+=' 释放失败 · '+str(exc)
            self.ready=False
    def publish(self,f):
        try:self.queue.put_nowait(f)
        except Full:self.lost+=1
    def submit(self,frame,cancel):
        if not self.ready or self.done.is_set() or self.p.passive or (frame.fd and not self.p.fd):raise RuntimeError('通道不允许本次发送')
        reply=Queue();self.pending.put_nowait((frame,time.monotonic()+1,reply,cancel));return reply
    def start(self):self.worker.start()
    def stop(self):self.done.set();self.worker.join(1);return not self.worker.is_alive()
    def take(self,n=3000):
        for _ in range(n):
            try:yield self.queue.get_nowait()
            except Empty:break
