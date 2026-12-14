"""DBC integer signals: (numeric id, extended) is the only message key."""
import re
from collections import OrderedDict
from .codec import compile_message


def key(raw):
    n, ext = raw & 0x7fffffff, bool(raw & 0x80000000)
    if not 0 <= raw <= 0xffffffff or n > (0x1fffffff if ext else 0x7ff):
        raise ValueError(f'无效 DBC ID {raw}')
    return n, ext


def decode_dbc_text(path):
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, "rb") as f:
        return f.read().decode("latin-1", errors="replace")


def parse_dbc(path):
    text = decode_dbc_text(path)
    messages = OrderedDict()
    val_tables = {}
    comments = []
    cur_msg = None
    re_bo = re.compile(r'^BO_\s+(\d+)\s+(\w+)\s*:\s*(\d+)\s+(\w+)')
    re_sg = re.compile(r'^SG_\s+(\w+)(?:\s+([Mm]\d*))?\s*:\s*(\d+)\|(\d+)@([01])([+-])\s*\(([^,]+),([^)]+)\)\s*\[\s*([^\]]*)\]\s*"([^"]*)"\s*(\S+)?')
    re_val = re.compile(r'^VAL_\s+(\d+)\s+(\w+)\s+(.+?);\s*$')
    re_cm = re.compile(r'^CM_\s+SG_\s+(\d+)\s+(\w+)\s+"(.*)";\s*$', re.DOTALL)
    # 报文周期与信号初值：属性区在文件尾部，先收集再统一回填，不依赖行序
    re_ba_cycle = re.compile(r'^BA_\s+"GenMsgCycleTime"\s+BO_\s+(\d+)\s+(-?\d+)')
    re_ba_start = re.compile(
        r'^BA_\s+"GenSigStartValue"\s+SG_\s+(\d+)\s+(\w+)\s+(-?[0-9.eE+]+)')
    cycle_ms = {}
    start_vals = {}

    for lineno, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        if s.startswith(('SG_MUL_VAL_ ', 'SIG_VALTYPE_ ')):
            raise ValueError(f'第 {lineno} 行：暂不支持扩展复用或浮点信号')
        m = re_bo.match(s)
        if not m and s.startswith('BO_ '):
            raise ValueError(f'第 {lineno} 行：报文语法不支持')
        if m:
            raw_id = int(m.group(1))
            dlc = int(m.group(3))
            if dlc <= 0:          # VECTOR__INDEPENDENT_SIG_MSG 等伪条目，非真实报文
                cur_msg = None
                continue
            ext = bool(raw_id & 0x80000000)   # 最高位为 1 表示 29 位扩展帧
            mid = raw_id & 0x7FFFFFFF
            cur_msg = key(raw_id)
            if cur_msg in messages or dlc > 64:
                raise ValueError(f'第 {lineno} 行：报文重复或长度超过 64 B')
            messages[cur_msg] = {"id": mid, "name": m.group(2), "dlc": dlc,
                             "ext": ext, "transmitter": m.group(4),
                             "cycle_ms": None, "signals": []}
            continue
        m = re_sg.match(s)
        if not m and s.startswith('SG_ '):
            raise ValueError(f'第 {lineno} 行：信号语法不支持')
        if m and cur_msg is not None:
            mm = m.group(9).split("|")
            try:
                smin = float(mm[0]) if len(mm)>0 and mm[0] else None
                smax = float(mm[1]) if len(mm)>1 and mm[1] else None
            except ValueError:
                smin = smax = None
            messages[cur_msg]["signals"].append({
                "name": m.group(1), "mux": m.group(2),
                "start_bit": int(m.group(3)), "length": int(m.group(4)),
                "byte_order": int(m.group(5)), "is_signed": m.group(6)=="-",
                "factor": float(m.group(7)), "offset": float(m.group(8)),
                "min": smin, "max": smax, "unit": m.group(10), "start_value": None,
                "receivers": m.group(11).split(",") if m.group(11) else []})
            continue
        m = re_val.match(s)
        if m:
            pairs = re.findall(r'(-?\d+)\s+"([^"]*)"', m.group(3))
            if pairs:
                val_tables[(key(int(m.group(1))), m.group(2))] = {int(k): v for k, v in pairs}
            continue
        m = re_cm.match(s)
        if m:
            comments.append({"mid": key(int(m.group(1))), "sig": m.group(2), "text": m.group(3).replace('\\"', '"')})
            continue
        m = re_ba_cycle.match(s)
        if m:
            cycle_ms[key(int(m.group(1)))] = int(m.group(2))
            continue
        m = re_ba_start.match(s)
        if m:
            start_vals[(key(int(m.group(1))), m.group(2))] = float(m.group(3))
            continue

    # 属性统一回填
    for mid, ms in cycle_ms.items():
        if mid in messages:
            messages[mid]["cycle_ms"] = ms
    for (mid, sname), v in start_vals.items():
        msg = messages.get(mid)
        if not msg:
            continue
        for sig in msg["signals"]:
            if sig["name"] == sname:
                sig["start_value"] = v
                break

    notes = {(c['mid'], c['sig']): c['text'] for c in comments}
    for k, msg in messages.items():
        for sig in msg['signals']:
            ix = (k, sig['name'])
            sig.update(comment=notes.get(ix, ''), enums=val_tables.get(ix, {}))
        compile_message(msg)
    if not messages:
        raise ValueError('没有有效报文')
    return messages, val_tables, comments
