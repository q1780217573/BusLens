"""Load the installed PEAK API; allow an exact, verified offline copy if absent."""
from pathlib import Path
import hashlib,ctypes,sys,os

SDK_SHA='2f273d021197e30d7b44fffde8587e5d4b138b41f6a3c1f27d994b53feeb538e'

class ScalarAPI:
    """PCAN-Basic DWORD scalar calls. Delegate arrays, strings and frames unchanged."""
    def __init__(self,api):
        self.api=api;self.dll=getattr(api,'_PCANBasic__m_dllBasic',None)
    def __getattr__(self,k):return getattr(self.api,k)
    def GetValue(self,h,k):
        from can.interfaces.pcan import basic as b
        if self.dll is None or k not in (b.PCAN_CHANNEL_CONDITION,b.PCAN_CHANNEL_FEATURES,b.PCAN_LISTEN_ONLY):return self.api.GetValue(h,k)
        v=ctypes.c_uint32(0);rc=self.dll.CAN_GetValue(h,k,ctypes.byref(v),ctypes.sizeof(v));return rc,v.value
    def SetValue(self,h,k,value):
        from can.interfaces.pcan import basic as b
        if self.dll is None or k!=b.PCAN_LISTEN_ONLY:return self.api.SetValue(h,k,value)
        v=ctypes.c_uint32(value);return self.dll.CAN_SetValue(h,k,ctypes.byref(v),ctypes.sizeof(v))


def basic_api():
    from can.interfaces.pcan import basic as b
    try:return ScalarAPI(b.PCANBasic())
    except OSError as error:
        if 'library not found' not in str(error):raise OSError('载入 PCANBasic 失败：请核对 x64 API 与依赖。'+str(error)) from error
        folder=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
        dll=folder/'PCAN-Basic'/'x64'/'PCANBasic.dll'
        if os.name!='nt' or not dll.is_file():raise OSError('未找到 PCANBasic.dll，请核对 PEAK x64 驱动与 PCAN-Basic API。仅安装 PCAN-View 不一定提供 API。') from error
        if hashlib.sha256(dll.read_bytes()).hexdigest()!=SDK_SHA:raise OSError('本地备用 PCAN-Basic 版本未验证，未加载。请使用系统安装版。')
        api=b.PCANBasic.__new__(b.PCANBasic)
        api._PCANBasic__m_dllBasic=ctypes.WinDLL(str(dll))
        return ScalarAPI(api)


def describe_error(api,rc,stage):
    from can.interfaces.pcan import basic as b
    code=int(getattr(rc,'value',rc));names=[k for k in vars(b) if k.startswith('PCAN_ERROR_') and getattr(b,k)==code];label='/'.join(names)
    try:
        ret,description=api.GetErrorText(code,9)
        text='' if ret else description.decode('utf-8','replace').strip()
    except Exception:text=''
    hint=''
    for suffix,msg in [('BUSOFF','总线关闭，核对接线、终端、速率和模式；没有自动复位'),('ILLPARAMVAL','参数值无效，检查位时序及 API 版本'),('ILLPARAMTYPE','当前驱动不支持该参数'),('INITIALIZE','通道未初始化或已被同一进程初始化'),('HWINUSE','硬件已占用'),('NETINUSE','网络已占用，请核实其他应用'),('NODRIVER','未匹配硬件驱动'),('CAUTION','实际位速率与请求不符，停止使用此连接'),('ILLMODE','硬件与 CAN / CAN FD 模式不匹配')]:
        if 'PCAN_ERROR_'+suffix in names:hint=msg;break
    return ' · '.join(t for t in (stage,f'0x{code:08X}',label,hint,text) if t)
