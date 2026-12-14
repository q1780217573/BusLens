"""Physical-address diagnostic reads; separate ISO-TP reassembly per transaction."""
from queue import Queue,Empty,Full
from threading import Event
from time import monotonic
from .logs import Frame
NRC_TEXT = {
    0x10: "通用拒绝",
    0x11: "服务不支持",
    0x12: "子功能不支持或格式不对",
    0x13: "长度或格式不对",
    0x21: "忙，请重试",
    0x22: "条件不满足",
    0x24: "请求序列错误",
    0x25: "请求序列错误（无响应本请求）",
    0x31: "请求超出范围",
    0x33: "安全访问被拒",
    0x34: "认证失败",
    0x35: "密钥无效",
    0x36: "超过尝试次数",
    0x37: "延时未到",
    0x38: "超过延时次数",
    0x3A: "所需时间未到",
    0x50: "安全访问未通过",
    0x70: "上传下载不被接受",
    0x71: "传输数据暂停",
    0x72: "编程失败",
    0x73: "块序号错误",
    0x78: "响应挂起",
    0x7E: "当前会话不支持该子功能",
    0x7F: "当前会话不支持该服务",
    0x92: "电压过高",
    0x93: "电压过低",
}

DTC_STATUS_BITS = [
    (0x01, "testFailed"),
    (0x02, "testFailedThisCycle"),
    (0x04, "pendingDTC"),
    (0x08, "confirmedDTC"),
    (0x10, "notCompletedSinceClear"),
    (0x20, "failedSinceClear"),
    (0x40, "notCompletedThisCycle"),
    (0x80, "warningIndicator"),
]


def dtc_code(b1, b2, b3):
    """3 字节 DTC → P0301 这种可读写法"""
    letter = "PCBU"[(b1 >> 6) & 0x03]
    d1 = (b1 >> 4) & 0x03
    rest = ((b1 & 0x0F) << 8) | b2
    return f"{letter}{d1}{rest:03X}{b3:02X}"


def parse_dtc(resp):
    """19 02 / 0A / 0B 等响应 → [{"code","status","bits"}]"""
    if len(resp) < 7 or resp[0] != 0x59:
        return []
    out = []
    i = 3
    # 19 01 的响应是「计数」格式：59 01 mask count(2字节)
    if len(resp) == 6 and resp[1] in (0x01,):
        return []
    while i + 4 <= len(resp):
        b1, b2, b3, st = resp[i], resp[i + 1], resp[i + 2], resp[i + 3]
        out.append({
            "code": dtc_code(b1, b2, b3),
            "status": st,
            "bits": [n for m, n in DTC_STATUS_BITS if st & m],
        })
        i += 4
    return out



def describe(req,res):
    if res[:1]==b'\x7f':return False,'NRC '+res[2:3].hex().upper()+' '+NRC_TEXT.get(res[2] if len(res)>2 else -1,'未知')
    if not res or res[0]!=req[0]+64:return False,'响应服务不匹配'
    if req[0] in (0x22,0x24):
        if res[1:3]!=req[1:3] or len(res)<4:return False,'响应标识或长度不匹配'
        return True,'DID '+res[1:3].hex().upper()+'  '+''.join(chr(v) if 32<=v<127 else '.' for v in res[3:])
    if res[1:2]!=req[1:2]:return False,'子功能不匹配'
    if req[0]==0x19:
        if req[1]==1:return (True,f'DTC 数量 {int.from_bytes(res[4:6],"big")}') if len(res)==6 else (False,'计数响应长度错误')
        if len(res)<3 or (len(res)-3)%4:return False,'DTC 响应长度错误'
        return True,'；'.join(f"{d['code']} {' '.join(d['bits'])}" for d in parse_dtc(res)) or '无故障记录'
    return True,'正响应'


def validate(req):
    if (len(req)==3 and req[0] in (0x22,0x24)) or (len(req)==3 and req[:2] in (b'\x19\x01',b'\x19\x02')) or req in (b'\x19\x0a',b'\x3e\x00'):return
    raise ValueError('在线仅支持窗口列出的读取与应答握手；其他 PDU 仅供离线编辑')


def query(session,tx,rx,ext,req,timeout,cancel):
    validate(req)
    if tx==rx or not all(0<=i<=(0x1fffffff if ext else 2047) for i in (tx,rx)):raise ValueError('请求/响应地址无效')
    inbox=Queue(256);overflow=Event();pending=0
    def listen(f):
        if f.aid==rx and f.ext==ext and f.rx and not f.remote and f.data:
            try:inbox.put_nowait(f.data)
            except Full:overflow.set()
    def check():
        if cancel.is_set() or not session.ready or session.done.is_set():raise RuntimeError('已取消或断开')
        if overflow.is_set():raise RuntimeError('响应队列溢出')
    def send(data):
        check();reply=session.submit(Frame(0,tx,data.ljust(8,b'\0'),ext,session.p.fd,False),cancel)
        end=monotonic()+1.2
        while True:
            check()
            try:err=reply.get(timeout=.04);break
            except Empty:
                if monotonic()>end:raise TimeoutError('驱动未返回')
        if err:raise RuntimeError(err)
    if session.listener:raise RuntimeError('诊断占用')
    session.listener=listen
    try:
        send(bytes([len(req)])+req);end=monotonic()+timeout;buf=bytearray();size=0;seq=1
        while True:
            check();remaining=end-monotonic()
            if remaining<=0:raise TimeoutError('等待响应超时')
            try:d=inbox.get(timeout=min(.04,remaining))
            except Empty:continue
            kind=d[0]>>4
            if kind==0:
                off=1 if d[0] else 2;n=d[0] if off==1 else (d[1] if len(d)>1 else 0)
                if not n or off+n>len(d):raise ValueError('单帧长度异常')
                res=d[off:off+n]
            elif kind==1:
                if size or len(d)<3:raise ValueError('首帧异常')
                size=int.from_bytes(d[:2],'big')&4095
                if not size or size<=len(d)-2:raise ValueError('不支持的首帧长度')
                buf.extend(d[2:]);send(bytes([48,0,0]));continue
            elif kind==2 and size:
                if d[0]&15!=seq:raise ValueError('连续帧序号错误')
                seq=(seq+1)%16;buf.extend(d[1:])
                if len(buf)<size:continue
                res=bytes(buf[:size])
            else:continue
            if res[:1]==b'\x7f' and res[1:2]!=req[:1]:continue
            if res==bytes([127,req[0],120]):
                pending+=1
                if pending>5:raise TimeoutError('响应挂起次数超限')
                end=monotonic()+max(timeout,2);continue
            return res,describe(req,res)
    finally:session.listener=None
