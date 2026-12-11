"""Retouching model (no GUI code, so it can be tested on its own).

Paints pixels from a source (an aligned frame or another result) into the
edited result with a soft round brush. Strokes can be undone and redone.
"""
import math
import numpy as np


class RetouchSession:
    def __init__(self, base, source_getter):
        """base: uint16 HxWx3 result (copied). source_getter(key) -> HxWx3 array."""
        self.img = np.array(base, copy=True)
        self.h, self.w = self.img.shape[:2]
        self.get_source = source_getter
        self.undo_stack, self.redo_stack = [], []
        self._stroke = None
        self._last = None
        self.radius = 40
        self.hardness = 0.5
        self.opacity = 1.0
        self.source_key = 0
        self._mask_cache = {}

    # ------------------------------------------------------------ brush
    def _mask(self, r):
        key = (r, round(self.hardness, 3))
        m = self._mask_cache.get(key)
        if m is None:
            yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
            d = np.sqrt(xx * xx + yy * yy)
            inner = r * self.hardness
            m = np.clip((r - d) / max(r - inner, 1e-3), 0, 1)
            m = (m * m * (3 - 2 * m)).astype(np.float32)[..., None]   # smoothstep
            if len(self._mask_cache) > 32:
                self._mask_cache.clear()
            self._mask_cache[key] = m
        return m

    def begin_stroke(self, x, y):
        self._stroke = []
        self.redo_stack.clear()
        self._last = None
        return self.stroke_to(x, y)

    def stroke_to(self, x, y):
        """Add dabs from the last point to (x, y). Returns dirty rect or None."""
        if self._stroke is None:
            return None
        r = max(int(self.radius), 1)
        pts = [(x, y)]
        if self._last is not None:
            lx, ly = self._last
            dist = math.hypot(x - lx, y - ly)
            step = max(1.0, r * 0.25)
            if dist < step:
                return None
            k = int(dist / step)
            pts = [(lx + (x - lx) * j / k, ly + (y - ly) * j / k) for j in range(1, k + 1)]
        self._last = pts[-1]
        src = self.get_source(self.source_key)
        rect = None
        for px, py in pts:
            rr = self._dab(int(round(px)), int(round(py)), r, src)
            if rr:
                rect = rr if rect is None else (min(rect[0], rr[0]), min(rect[1], rr[1]),
                                                max(rect[2], rr[2]), max(rect[3], rr[3]))
        return rect

    def _dab(self, cx, cy, r, src):
        x0, y0, x1, y1 = max(cx - r, 0), max(cy - r, 0), min(cx + r + 1, self.w), min(cy + r + 1, self.h)
        if x0 >= x1 or y0 >= y1:
            return None
        m = self._mask(r)[y0 - (cy - r):y1 - (cy - r), x0 - (cx - r):x1 - (cx - r)] * self.opacity
        before = self.img[y0:y1, x0:x1].copy()
        self._stroke.append((x0, y0, x1, y1, before))
        s = np.asarray(src[y0:y1, x0:x1], dtype=np.float32)
        out = before.astype(np.float32) * (1 - m) + s * m
        self.img[y0:y1, x0:x1] = np.clip(out + 0.5, 0, 65535).astype(np.uint16)
        return (x0, y0, x1, y1)

    def end_stroke(self):
        if self._stroke:
            self.undo_stack.append(self._stroke)
            if len(self.undo_stack) > 200:
                self.undo_stack.pop(0)
        self._stroke = None
        self._last = None

    # ------------------------------------------------------------ history
    def _swap(self, entry):
        """Capture the current pixels of every region, then restore entry in reverse."""
        now = [(x0, y0, x1, y1, self.img[y0:y1, x0:x1].copy()) for x0, y0, x1, y1, _ in entry]
        for x0, y0, x1, y1, data in reversed(entry):
            self.img[y0:y1, x0:x1] = data
        return now, self._bbox(entry)

    @staticmethod
    def _bbox(entry):
        return (min(e[0] for e in entry), min(e[1] for e in entry),
                max(e[2] for e in entry), max(e[3] for e in entry))

    def undo(self):
        if not self.undo_stack:
            return None
        now, rect = self._swap(self.undo_stack.pop())
        self.redo_stack.append(now)
        return rect

    def redo(self):
        if not self.redo_stack:
            return None
        entry = self.redo_stack.pop()
        before = [(x0, y0, x1, y1, self.img[y0:y1, x0:x1].copy()) for x0, y0, x1, y1, _ in entry]
        for x0, y0, x1, y1, data in entry:
            self.img[y0:y1, x0:x1] = data
        self.undo_stack.append(before)
        return self._bbox(entry)
