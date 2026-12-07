# -*- coding: utf-8 -*-
"""原始字节条（二进制 · 位级高亮 · 自动换行）

显示形式：每个字节 8 个 0/1 字符，字符从高到低（左 MSB、右 LSB），
字节之间留一个字符的空隙。字节多时按整字节换行，左侧给出行首字节
序号，位与字节天然对齐。

高亮：信号覆盖的 bit 直接填亮黄（#FFD400），被覆盖的字节铺一层浅
黄底并把字符转深色；同一字节内连续的位合并成一段，避免接缝。

get() 仍返回 HEX 字符串，和监控页「内容没变就不重绘」的比较逻辑
保持一致；set_text() 也接收 HEX。
"""

import re
import tkinter as tk
from tkinter import font as tkfont

BITS_PER_BYTE = 8


def sig_bit_pairs(sig):
    """信号覆盖的 (字节号, 位号) 列表，位序与 extract_raw 完全一致。

    Intel（byte_order=1）：start_bit 是 LSB，位号逐位加一。
    Motorola（byte_order=0）：start_bit 是 MSB，7→…→0 之后跳到 15 的锯齿。
    """
    start, length = sig["start_bit"], sig["length"]
    if sig["byte_order"] == 1:
        return [(p // 8, p % 8) for p in range(start, start + length)]
    out, bp = [], start
    for _ in range(length):
        out.append((bp // 8, bp % 8))
        bp = bp + 15 if bp % 8 == 0 else bp - 1
    return out


def _parse_hex(text):
    """HEX 字符串 -> 字节列表；格式不对返回 None（保持原内容不动）。"""
    if text is None:
        return []
    t = re.sub(r"[,;]", " ", str(text)).strip()
    if not t:
        return []
    parts = t.split()
    if len(parts) == 1 and len(parts[0]) > 2 and len(parts[0]) % 2 == 0:
        parts = [parts[0][i:i + 2] for i in range(0, len(parts[0]), 2)]
    out = []
    for p in parts:
        if len(p) > 2:
            return None
        try:
            out.append(int(p, 16) & 0xFF)
        except ValueError:
            return None
    return out


def _is_dark():
    try:
        import customtkinter as ctk
        return str(ctk.get_appearance_mode()).lower() == "dark"
    except Exception:
        return True


class BitHexBar(tk.Canvas):
    """只读原始字节条：二进制显示 + 位级高亮。"""

    DARK = dict(bg="#1E242C", fg="#DCE3EA", band="#FFF0B8", bit="#FFD400",
                hl_fg="#141414", sel="#3A5F8A", sel_fg="#FFFFFF",
                mut="#7A828C", border="#3A4149")
    LIGHT = dict(bg="#F7F7F7", fg="#1A1A1A", band="#FFF3B8", bit="#FFC400",
                 hl_fg="#141414", sel="#BBD7F2", sel_fg="#141414",
                 mut="#8A8F96", border="#D0D4D8")

    PAD = 8
    LINE_H = 20
    MAX_BPL = 8        # 每行最多 8 字节，和 hex dump 的习惯一致
    MIN_BPL = 4

    def __init__(self, master, height=30, font=("Consolas", 12),
                 placeholder="", **kw):
        self._pal = self.DARK if _is_dark() else self.LIGHT
        super().__init__(master, height=height, bg=self._pal["bg"],
                         highlightthickness=1,
                         highlightbackground=self._pal["border"],
                         takefocus=1, **kw)
        self._base_h = height
        self._font = tkfont.Font(family=font[0], size=font[1])
        self._cw = max(self._font.measure("0"), 1)
        self._data = []
        self._hex = ""
        self._placeholder = placeholder
        self._items = []        # 每字节 8 个字符 item
        self._geom = []         # 每字节 (x, y, w, h)
        self._rects = []
        self._sel_rects = []
        self._hl_bits = set()
        self._want_bits = set()
        self._sel = (None, None)
        self._sel_anchor = None
        self._per_line = self.MAX_BPL
        self._lines = 1
        self._last_w = -1
        self.bind("<Configure>", self._on_config)
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<Control-c>", self._on_copy)
        self.bind("<Control-C>", self._on_copy)
        self.bind("<Button-3>", self._on_menu)
        self._redraw()

    # ---------------- 对外接口 ----------------

    def get(self):
        """返回 HEX，与旧的 Entry 语义一致（监控页用它判断要不要重绘）。"""
        return self._hex

    def set_text(self, text):
        if text is None:
            text = ""
        text = str(text)
        if text == self._hex:
            return
        data = _parse_hex(text)
        if data is None:
            return                  # 非法输入不破坏当前显示
        self._hex = text
        self._data = data
        self._redraw()

    def highlight_bits(self, pairs):
        """pairs: 可迭代的 (字节号, 位号)；空集合即清除。"""
        self._clear_hl()
        if not self._data or not pairs:
            return
        n = len(self._data)
        bits = {(b, p) for (b, p) in pairs if 0 <= p < 8 and 0 <= b < n}
        if not bits:
            return
        self._hl_bits = set(bits)
        self._want_bits = set(bits)

        # 1) 字节浅黄底（整字节 8 位宽）
        for b in sorted({b for b, _ in bits}):
            x, y, w, h = self._geom[b]
            r = self.create_rectangle(x - 1, y - 2, x + w + 1, y + h + 2,
                                      fill=self._pal["band"], outline="")
            self._rects.append(r)
            for item in self._items[b]:
                self.itemconfigure(item, fill=self._pal["hl_fg"])

        # 2) 精确到 bit 的亮黄块：同一字节内连续的位合并
        by_byte = {}
        for b, p in bits:
            by_byte.setdefault(b, set()).add(p)
        for b, ps in by_byte.items():
            ps = sorted(ps)
            runs, s, prev = [], ps[0], ps[0]
            for p in ps[1:]:
                if p == prev + 1:
                    prev = p
                else:
                    runs.append((s, prev))
                    s = prev = p
            runs.append((s, prev))
            x, y, w, h = self._geom[b]
            for lo, hi in runs:
                # 字节内从左到右是 bit7..bit0
                xa = x + (7 - hi) * self._cw
                xb = x + (7 - lo + 1) * self._cw
                r = self.create_rectangle(xa, y - 2, xb, y + h + 2,
                                          fill=self._pal["bit"], outline="")
                self._rects.append(r)

        self.tag_raise("ch")

    def clear_highlight(self):
        self._want_bits = set()
        self._clear_hl()

    def highlighted_bits(self):
        return set(self._hl_bits)

    def char_fill(self, byte_idx, bit_idx):
        """指定 bit 字符的当前字色，验证脚本用。"""
        try:
            return self.itemcget(self._items[byte_idx][7 - bit_idx], "fill")
        except Exception:
            return ""

    def layout_info(self):
        """(每行字节数, 行数)，验证换行用。"""
        return self._per_line, self._lines

    def selection_get(self):
        a, b = self._sel
        if a is None or b is None or b <= a:
            return ""
        return " ".join(format(self._data[i], "08b")
                        for i in range(a, min(b, len(self._data))))

    def _get_hex(self):
        return " ".join(f"{b:02X}" for b in self._data)

    def _get_bin(self):
        return " ".join(format(b, "08b") for b in self._data)

    # ---------------- 布局与绘制 ----------------

    def _usable_width(self):
        w = self.winfo_width()
        return w if w > 1 else 600          # 首次绘制前的兜底宽度

    def _compute_layout(self, width):
        """按可用宽度算每行字节数与行数。

        优先 8 字节一行（hex dump 习惯）；宽度不够时直接降到 4 字节
        一行，不做 6、7 这种会把同一组字节拆歪的档位。
        """
        byte_w = BITS_PER_BYTE * self._cw + self._cw      # 8 位 + 1 字符空隙
        fit = int((width - 2 * self.PAD) // byte_w)
        if fit >= self.MAX_BPL:
            n = self.MAX_BPL
        elif fit >= self.MIN_BPL:
            n = self.MIN_BPL
        else:
            n = max(1, fit)
        lines = max(1, (len(self._data) + n - 1) // n)
        return n, lines

    def _redraw(self):
        if getattr(self, "_in_redraw", False):
            return                  # configure(height) 可能同步触发 Configure
        self._in_redraw = True
        try:
            self._redraw_inner()
        finally:
            self._in_redraw = False

    def _redraw_inner(self):
        self.delete("all")
        self._items = []
        self._geom = []
        self._rects = []
        self._sel_rects = []
        self._hl_bits = set()
        self._want_bits = set()
        self._sel = (None, None)
        self._sel_anchor = None

        if not self._data:
            self._per_line, self._lines = self.MAX_BPL, 1
            self.configure(height=self._base_h)
            if self._placeholder:
                self.create_text(self.PAD, self._base_h // 2,
                                 text=self._placeholder, anchor="w",
                                 font=self._font, fill=self._pal["mut"],
                                 tags=("ph",))
            return

        width = self._usable_width()
        self._per_line, self._lines = self._compute_layout(width)
        gutter = (3 * self._cw + 6) if self._lines > 1 else 0
        # 有行号后可用宽度变窄，必要时再降一档
        if self._lines > 1:
            n2, l2 = self._compute_layout(width - gutter)
            if n2 < self._per_line:
                self._per_line, self._lines = n2, l2

        top = 6
        h = max(self._base_h, top * 2 + self._lines * self.LINE_H)
        self.configure(height=h)
        byte_w = BITS_PER_BYTE * self._cw + self._cw

        for b, val in enumerate(self._data):
            line, col = divmod(b, self._per_line)
            x = self.PAD + gutter + col * byte_w
            y = top + line * self.LINE_H + (self.LINE_H - self._cw) // 2
            bits = format(val, "08b")
            items = []
            for k, ch in enumerate(bits):
                item = self.create_text(x + k * self._cw, y, text=ch,
                                        anchor="nw", font=self._font,
                                        fill=self._pal["fg"], tags=("ch",))
                items.append(item)
            self._items.append(items)
            self._geom.append((x, y, BITS_PER_BYTE * self._cw, self._cw))

        if self._lines > 1:
            for line in range(self._lines):
                b0 = line * self._per_line
                self.create_text(self.PAD, top + line * self.LINE_H +
                                 (self.LINE_H - self._cw) // 2,
                                 text=f"{b0:02d}", anchor="nw",
                                 font=self._font, fill=self._pal["mut"],
                                 tags=("ln",))

        self._last_w = width

    def _on_config(self, _event=None):
        if not self._data:
            return
        w = self._usable_width()
        if w == self._last_w:
            return
        bits = set(self._want_bits)
        self._redraw()
        if bits:
            self.highlight_bits(bits)

    # ---------------- 高亮清理 ----------------

    def _clear_hl(self):
        for r in self._rects:
            try:
                self.delete(r)
            except Exception:
                pass
        self._rects = []
        self._hl_bits = set()
        for items in self._items:
            for item in items:
                try:
                    self.itemconfigure(item, fill=self._pal["fg"])
                except Exception:
                    pass

    # ---------------- 选中与复制（按字节） ----------------

    def _byte_at(self, x, y):
        if not self._geom:
            return 0
        gutter = (3 * self._cw + 6) if self._lines > 1 else 0
        byte_w = BITS_PER_BYTE * self._cw + self._cw
        line = max(0, min(self._lines - 1,
                          int((y - 6) // self.LINE_H)))
        col = int((x - self.PAD - gutter) // byte_w)
        col = max(0, min(self._per_line - 1, col))
        idx = line * self._per_line + col
        return max(0, min(len(self._data), idx))

    def _on_press(self, event):
        self.focus_set()
        self.clear_highlight()
        b = self._byte_at(event.x, event.y)
        self._sel_anchor = b
        self._sel = (b, b)
        self._draw_sel()

    def _on_drag(self, event):
        if self._sel_anchor is None:
            return
        b = self._byte_at(event.x, event.y)
        self._sel = (min(self._sel_anchor, b),
                     max(self._sel_anchor, b) + 1)
        self._draw_sel()

    def _draw_sel(self):
        for r in self._sel_rects:
            try:
                self.delete(r)
            except Exception:
                pass
        self._sel_rects = []
        for items in self._items:
            for item in items:
                self.itemconfigure(item, fill=self._pal["fg"])
        a, b = self._sel
        if a is None or b is None or b <= a:
            return
        for i in range(a, min(b, len(self._geom))):
            x, y, w, h = self._geom[i]
            r = self.create_rectangle(x - 1, y - 2, x + w + 1, y + h + 2,
                                      fill=self._pal["sel"], outline="")
            self._sel_rects.append(r)
            for item in self._items[i]:
                self.itemconfigure(item, fill=self._pal["sel_fg"])
        self.tag_raise("ch")

    def _copy(self, s):
        try:
            self.clipboard_clear()
            self.clipboard_append(s)
        except Exception:
            pass

    def _on_copy(self, _event=None):
        self._copy(self.selection_get() or self._get_bin())
        return "break"

    def _on_menu(self, event):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="复制全部（HEX）",
                      command=lambda: self._copy(self._get_hex()))
        m.add_command(label="复制全部（二进制）",
                      command=lambda: self._copy(self._get_bin()))
        if self.selection_get():
            m.add_command(label="复制选中（二进制）",
                          command=lambda: self._copy(self.selection_get()))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
