# V3 reference functions only, for regression testing.
def extract_raw(data, sig):
    length, start = (sig['length'], sig['start_bit'])
    if sig['byte_order'] == 1:
        bits = [start + i for i in range(length)]
    else:
        bits, bp = ([], start)
        for _ in range(length):
            bits.append(bp)
            bp = bp + 15 if bp % 8 == 0 else bp - 1
    raw = 0
    for i, bp in enumerate(bits):
        bi, bo = (bp // 8, bp % 8)
        if bi >= len(data):
            return None
        if sig['byte_order'] == 1:
            raw |= (data[bi] >> bo & 1) << i
        else:
            raw = raw << 1 | data[bi] >> bo & 1
    if sig['is_signed'] and raw >= 1 << length - 1:
        raw -= 1 << length
    return raw

def decode_message(data, msg, extract=None):
    """
    按 DBC 定义解码一帧，处理多路复用信号。
    返回 [(signal, raw, phys), ...]，仅含当前 mux 值下有效的信号。
    """
    ex = extract or extract_raw
    mux_val = None
    for sig in msg.get('signals', []):
        if sig.get('mux') == 'M':
            r = ex(data, sig)
            if r is not None:
                mux_val = r
            break
    out = []
    for sig in msg.get('signals', []):
        mk = sig.get('mux')
        if mk and mk != 'M' and mk.startswith('m'):
            try:
                want = int(mk[1:])
            except ValueError:
                want = None
            if want is not None and (mux_val is None or want != mux_val):
                continue
        raw = ex(data, sig)
        if raw is None:
            continue
        out.append((sig, raw, raw * sig['factor'] + sig['offset']))
    return out
