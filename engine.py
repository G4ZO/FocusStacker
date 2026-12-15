"""Focus stacking engine.

Pipeline
  1. Quick pass on half-size images: pairwise alignment (ECC, affine = shift +
     rotation + scale for focus breathing), chained to a reference frame,
     common crop and exposure gains.
  2. Full-size pass: each frame is warped (one warp = align + scale + crop),
     cached to disk for retouching, and its focus energy is computed. Methods
     A (weighted average) and C (pyramid) are accumulated while streaming.
  3. Depth map refinement, then method B (depth map) is composed from cache.

All heavy image operations go through OpenCV so they run on the GPU through
OpenCL (cv2.UMat) when it is available, and multithreaded on the CPU otherwise.
"""
import os
import math
import shutil
import tempfile
from dataclasses import dataclass, field

import numpy as np
import cv2

import fs_io
from i18n import tr, method_name


class _MN(dict):
    def __getitem__(self, k):
        return method_name(k)


METHOD_NAMES = _MN(A=1, B=1, C=1)


class Cancelled(Exception):
    pass


@dataclass
class Settings:
    methods: tuple = ('B', 'C')
    radius: float = 6.0          # focus-measure window (pixels at full size)
    smoothing: float = 4.0       # depth map smoothing
    align: bool = True
    reference: str = 'middle'    # first | middle | last
    crop: bool = True
    normalize_exposure: bool = True
    use_gpu: bool = True
    scale: float = 1.0           # <1 for a fast preview
    weight_power: float = 4.0    # method A
    pyramid_levels: int = 0      # 0 = automatic
    cache_dir: str = ''          # '' = temporary folder
    local_align: bool = False    # residual non-rigid alignment (optical flow) after the global one


@dataclass
class StackResult:
    frames: list                 # paths of aligned, cropped uint16 .npy frames
    source_paths: list
    results: dict                # method letter -> uint16 RGB
    depth: np.ndarray            # float32, frame index per pixel (fractional)
    confidence: np.ndarray
    is_linear: bool
    source_kind: str
    reference_path: str
    cache_dir: str
    gpu_used: bool
    log: list = field(default_factory=list)

    def load_frame(self, i, mmap=True):
        return np.load(self.frames[i], mmap_mode='r' if mmap else None)

    def cleanup(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)


class _Dev:
    def __init__(self, want_gpu):
        self.gpu = bool(want_gpu) and cv2.ocl.haveOpenCL()
        cv2.ocl.setUseOpenCL(self.gpu)
        self.name = 'CPU'
        if self.gpu:
            try:
                d = cv2.ocl.Device_getDefault()
                self.name = f'GPU (OpenCL): {d.name()}'
            except Exception:
                self.name = 'GPU (OpenCL)'

    def up(self, a):
        return cv2.UMat(np.ascontiguousarray(a)) if self.gpu else a

    @staticmethod
    def down(a):
        return a.get() if isinstance(a, cv2.UMat) else a


def _gray_perceptual(rgb16, linear):
    g = cv2.cvtColor(rgb16, cv2.COLOR_RGB2GRAY).astype(np.float32) / 65535.0
    if linear:
        g = np.power(np.maximum(g, 0), 1 / 2.2)
    return g


def _ecc(template, inp):
    """Affine warp W with inp(W·x) ≈ template(x). Coarse to fine."""
    w = np.eye(2, 3, dtype=np.float32)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)
    prev = None
    ok = False
    for s in (0.25, 0.5, 1.0):
        t = cv2.resize(template, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else template
        i = cv2.resize(inp, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else inp
        if min(t.shape) < 40:
            continue
        if prev is not None:
            w[:, 2] *= s / prev
        try:
            _, w = cv2.findTransformECC(t, i, w, cv2.MOTION_AFFINE, crit, None, 5)
            ok = True
        except cv2.error:
            pass
        prev = s
    if prev is not None and prev != 1.0:
        w[:, 2] *= 1.0 / prev
    return w, ok


DEAD_ZONE = 0.15   # px at proc size


def _local_fields(warped_small, valid, ref, gains, q=4):
    """Smooth residual displacement fields D_i (at 1/q of proc size) such that
    ref(x) ≈ frame_i(x + D_i(x)) after the global alignment.

    Neighbouring frames are compared (they look alike: focus changes little),
    and the fields are chained outward from the reference frame. The flow is
    heavily smoothed: it is meant for slow, large-scale deformation (uneven
    breathing, a slightly moving subject), not for per-hair detail."""
    n = len(warped_small)
    h, w = warped_small[0].shape
    hq, wq = max(h // q, 8), max(w // q, 8)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    sigma = max(w, h) / 30.0
    limit = max(w, h) * 0.02
    dead = DEAD_ZONE
    vmask = cv2.erode(valid.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32)
    vm_blur = cv2.GaussianBlur(vmask, (0, 0), sigma) + 1e-6

    def u8(i):
        g = np.clip(warped_small[i], 0, 1) * (gains[i] ** (1 / 2.2))
        return np.clip(g * 255, 0, 255).astype(np.uint8)

    def pair_flow(a, b):
        f = dis.calc(u8(a), u8(b), None)
        # smooth only inside the valid area (normalized convolution), then clamp
        f = cv2.GaussianBlur(f * vmask[..., None], (0, 0), sigma) / vm_blur[..., None]
        mag = np.linalg.norm(f, axis=2, keepdims=True)
        # soft dead-zone: sub-threshold motion is measurement noise, and noise would add up
        # along the chain of frames; only real deformation gets through
        f = f * np.clip(1.0 - dead / (mag + 1e-6), 0, 1)
        f = f * np.minimum(1.0, limit / (mag + 1e-6))
        return f.astype(np.float32)

    gy, gx = np.mgrid[0:h, 0:w].astype(np.float32)
    D = [None] * n
    zero = np.zeros((h, w, 2), np.float32)
    D[ref] = zero
    for direction in (1, -1):
        prev = ref
        acc = zero
        k = ref + direction
        while 0 <= k < n:
            f = pair_flow(prev, k)        # prev(x) ≈ k(x + f(x))
            # D_k(x) = D_prev(x) + f(x + D_prev(x))
            fx = cv2.remap(f[..., 0], gx + acc[..., 0], gy + acc[..., 1], cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_REPLICATE)
            fy = cv2.remap(f[..., 1], gx + acc[..., 0], gy + acc[..., 1], cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_REPLICATE)
            acc = acc + np.dstack([fx, fy])
            D[k] = acc
            prev, k = k, k + direction
    return [cv2.resize(d, (wq, hq), interpolation=cv2.INTER_AREA) for d in D]


def _to3(m):
    return np.vstack([m, [0, 0, 1]]).astype(np.float64)


def _largest_valid_rect(mask):
    """Greedy shrink of the full rectangle until it holds no invalid pixel."""
    y0, x0, y1, x1 = 0, 0, mask.shape[0], mask.shape[1]
    inv = ~mask
    while y1 - y0 > 2 and x1 - x0 > 2:
        sub = inv[y0:y1, x0:x1]
        if not sub.any():
            break
        cand = {'top': sub[0].sum(), 'bottom': sub[-1].sum(),
                'left': sub[:, 0].sum(), 'right': sub[:, -1].sum()}
        side = max(cand, key=cand.get)
        if side == 'top':
            y0 += 1
        elif side == 'bottom':
            y1 -= 1
        elif side == 'left':
            x0 += 1
        else:
            x1 -= 1
    return x0, y0, x1, y1


def _focus_energy(img_f, linear, radius, dev):
    g = cv2.cvtColor(img_f, cv2.COLOR_RGB2GRAY)
    if linear:
        g = cv2.pow(cv2.max(g, 0.0), 1 / 2.2)
    g = cv2.GaussianBlur(g, (0, 0), 0.7)
    lap = cv2.Laplacian(g, cv2.CV_32F, ksize=3)
    e = cv2.multiply(lap, lap)
    return cv2.GaussianBlur(e, (0, 0), max(radius, 0.5))


def refine_depth(idx, conf, n, smoothing):
    """Median filter + fill low-confidence (flat) areas from their surroundings."""
    h, w = idx.shape
    k = int(2 * round(max(smoothing, 0)) + 1)
    if n <= 255:
        med = cv2.medianBlur(idx.astype(np.uint8), max(k, 1)).astype(np.float32) if k > 1 else idx.astype(np.float32)
    else:
        med = cv2.medianBlur(idx.astype(np.uint16), min(k, 5)).astype(np.float32) if k > 1 else idx.astype(np.float32)
    p = float(np.percentile(conf[::4, ::4], 90)) + 1e-12
    c = np.clip(conf / p * 4.0, 0, 1).astype(np.float32)
    c = c * c
    # normalized convolution at quarter size (wide blur)
    f = 4
    sw, sh = max(w // f, 1), max(h // f, 1)
    ms = cv2.resize(med, (sw, sh), interpolation=cv2.INTER_AREA)
    cs = cv2.resize(c, (sw, sh), interpolation=cv2.INTER_AREA) + 1e-6
    sigma = max(sw, sh) / 40.0
    num = cv2.GaussianBlur(ms * cs, (0, 0), sigma)
    den = cv2.GaussianBlur(cs, (0, 0), sigma)
    fill = cv2.resize(num / den, (w, h), interpolation=cv2.INTER_LINEAR)
    d = c * med + (1 - c) * fill
    if smoothing > 0:
        d = cv2.GaussianBlur(d, (0, 0), smoothing * 0.5)
    return np.clip(d, 0, n - 1).astype(np.float32)


class FocusStacker:
    def __init__(self, settings=None, progress=None, preview=None):
        self.s = settings or Settings()
        self.progress = progress or (lambda f, m: None)
        self.preview = preview
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _tick(self, f, msg):
        if self._cancel:
            raise Cancelled()
        self.progress(f, msg)

    # ------------------------------------------------------------------ main
    def run(self, paths):
        s = self.s
        paths = list(paths)
        n = len(paths)
        if n < 2:
            raise ValueError(tr('need2'))
        kinds = {fs_io.kind_of(p) for p in paths}
        if len(kinds) > 1:
            raise ValueError(tr('mixed'))
        kind = kinds.pop()
        dev = _Dev(s.use_gpu)
        log = [tr('device', d=dev.name), tr('n_images', n=n, k=kind)]
        ref = {'first': 0, 'last': n - 1}.get(s.reference, n // 2)
        want = set(s.methods) & {'A', 'B', 'C'} or {'B'}
        s = Settings(**{**s.__dict__, 'methods': tuple(sorted(want))})
        self.s = s

        # ---------------- pass 1: alignment on small images
        smalls, means = [], []
        proc_w = proc_h = None
        for i, p in enumerate(paths):
            self._tick(0.25 * i / n, tr('align_read', f=os.path.basename(p)))
            a, linear = fs_io.load_image(p, half_size=True)
            g = _gray_perceptual(a, linear)
            if proc_w is None:
                sc = min(1.0, 1600.0 / max(g.shape))
                proc_w, proc_h = int(round(g.shape[1] * sc)), int(round(g.shape[0] * sc))
            g = cv2.resize(g, (proc_w, proc_h), interpolation=cv2.INTER_AREA)
            smalls.append(g)
        T = [np.eye(3) for _ in range(n)]
        if s.align:
            W = [None] * n
            for i in range(1, n):
                self._tick(0.25 + 0.1 * i / n, tr('align_step', i=i, n=n - 1))
                w, ok = _ecc(smalls[i - 1], smalls[i])
                if not ok:
                    log.append(tr('align_fail', i=i + 1))
                W[i] = _to3(w)
            for i in range(ref + 1, n):
                T[i] = W[i] @ T[i - 1]
            for i in range(ref - 1, -1, -1):
                T[i] = np.linalg.inv(W[i + 1]) @ T[i + 1]
            for i in range(n):
                sc_ = math.sqrt(abs(np.linalg.det(T[i][:2, :2])))
                if abs(sc_ - 1) > 0.15 or np.abs(T[i][:2, 2]).max() > 0.2 * proc_w:
                    log.append(tr('odd_motion', i=i + 1))
        # common valid area and exposure gains (in proc coords)
        valid = np.ones((proc_h, proc_w), bool)
        warped_small = []
        for i in range(n):
            ws = cv2.warpAffine(smalls[i], T[i][:2].astype(np.float32), (proc_w, proc_h),
                                flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=-1)
            valid &= ws >= 0
            warped_small.append(ws)
        if s.crop and s.align:
            x0, y0, x1, y1 = _largest_valid_rect(cv2.erode(valid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        else:
            x0, y0, x1, y1 = 0, 0, proc_w, proc_h
        gains = np.ones(n)
        if s.normalize_exposure:
            reg = valid[y0:y1, x0:x1]
            lin = [np.power(np.maximum(ws[y0:y1, x0:x1][reg], 0), 2.2).mean() for ws in warped_small]
            for i in range(n):
                gains[i] = np.clip(lin[ref] / max(lin[i], 1e-9), 0.7, 1.4)
            if np.abs(gains - 1).max() > 0.02:
                log.append(tr('expo', a=gains.min(), b=gains.max()))
        fields = None
        if s.local_align and s.align and n > 2:
            self._tick(0.34, tr('local_align'))
            fields = _local_fields(warped_small, valid, ref, gains)
            mx = max(float(np.abs(f).max()) for f in fields)
            log.append(tr('local_align_log', px=mx))
        del smalls, warped_small
        grid = None

        # ---------------- pass 2: full-size warp, cache, focus energy, A & C
        cache = s.cache_dir or tempfile.mkdtemp(prefix='focusstack_')
        os.makedirs(cache, exist_ok=True)
        frame_paths = []
        best = idx = None
        accA = accAw = None
        pyr_fused = pyr_best = pyr_base = None
        pyr_min = pyr_max = None
        n_avg = 0
        e_norm = None
        out_w = out_h = None
        levels = 0
        sizes = None
        for i, p in enumerate(paths):
            self._tick(0.35 + 0.5 * i / n, tr('processing', i=i + 1, n=n, f=os.path.basename(p)))
            a, linear = fs_io.load_image(p)
            H, Wd = a.shape[:2]
            sx, sy = Wd / proc_w, H / proc_h
            S = np.diag([sx, sy, 1.0])
            so = s.scale
            if out_w is None:
                out_w = max(int(round((x1 - x0) * sx * so)), 8)
                out_h = max(int(round((y1 - y0) * sy * so)), 8)
            # out pixel -> ref full -> frame-i full
            Sout_inv = np.diag([1 / so, 1 / so, 1.0])
            Tr = np.array([[1, 0, x0 * sx * so], [0, 1, y0 * sy * so], [0, 0, 1.0]])
            M = S @ T[i] @ np.linalg.inv(S) @ Sout_inv @ Tr
            src = dev.up(a)
            interp = cv2.INTER_CUBIC
            if so < 0.75:
                # pre-shrink for clean downsampling, then adjust the map
                src = cv2.resize(src, None, fx=so, fy=so, interpolation=cv2.INTER_AREA)
                M = np.diag([so, so, 1.0]) @ M
            warped = cv2.warpAffine(src, M[:2].astype(np.float32), (out_w, out_h),
                                    flags=interp | cv2.WARP_INVERSE_MAP,
                                    borderMode=cv2.BORDER_REFLECT)
            if fields is not None and i != ref:
                # residual field: proc coords -> output pixels
                fpx = cv2.resize(fields[i], (proc_w, proc_h), interpolation=cv2.INTER_LINEAR)
                fpx = fpx[y0:y1, x0:x1]
                fpx = cv2.resize(fpx, (out_w, out_h), interpolation=cv2.INTER_LINEAR) * float(sx * so)
                if grid is None:
                    gy_, gx_ = np.mgrid[0:out_h, 0:out_w].astype(np.float32)
                    grid = (gx_, gy_)
                mx_ = dev.up(grid[0] + fpx[..., 0])
                my_ = dev.up(grid[1] + fpx[..., 1])
                warped = cv2.remap(warped, mx_, my_, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
                del fpx, mx_, my_
            if gains[i] != 1.0:
                gi = float(gains[i] if linear else gains[i] ** (1 / 2.2))
                warped = cv2.multiply(warped, (gi, gi, gi, 0))
            host = dev.down(warped)
            fp = os.path.join(cache, f'frame_{i:04d}.npy')
            np.save(fp, host)
            frame_paths.append(fp)
            del a, host
            img_f = cv2.multiply(warped, (1 / 65535.0,) * 3 + (0,), dtype=cv2.CV_32F)
            e = _focus_energy(img_f, linear, s.radius * so, dev)

            if best is None:
                best = e
                idx = dev.up(np.zeros((out_h, out_w), np.float32))
                m = None
            else:
                m = cv2.compare(e, best, cv2.CMP_GT)
                cv2.copyTo(dev.up(np.full((out_h, out_w), float(i), np.float32)), m, idx)
                best = cv2.max(e, best)
            if self.preview is not None:
                self._send_preview(warped, m, idx, i, n, linear, out_w, out_h, dev)

            if 'A' in s.methods:
                if e_norm is None:
                    e_norm = 1.0 / (cv2.mean(e)[0] + 1e-12)
                wgt = cv2.pow(cv2.multiply(e, e_norm), s.weight_power / 2)
                wgt = cv2.add(wgt, 1e-20)
                w3 = cv2.merge([wgt, wgt, wgt])
                contrib = cv2.multiply(img_f, w3)
                accA = contrib if accA is None else cv2.add(accA, contrib)
                accAw = wgt if accAw is None else cv2.add(accAw, wgt)

            if 'C' in s.methods:
                if levels == 0:
                    levels = s.pyramid_levels or max(1, min(10, int(math.log2(min(out_w, out_h) / 24))))
                    sizes = [(out_w, out_h)]
                    for _ in range(levels):
                        sizes.append(((sizes[-1][0] + 1) // 2, (sizes[-1][1] + 1) // 2))
                # Work in a perceptual (gamma) space: in linear RAW data the shadows
                # are tiny numbers, and detail from bright neighbours drives them
                # below zero -> pure black.
                img_c = cv2.pow(cv2.max(img_f, 0.0), 1 / 2.2) if linear else img_f
                # per-pixel range of the whole stack: the result is kept inside it
                if pyr_min is None:
                    pyr_min, pyr_max = img_c, img_c
                else:
                    pyr_min, pyr_max = cv2.min(pyr_min, img_c), cv2.max(pyr_max, img_c)
                gauss = [img_c]
                for k in range(levels):
                    gauss.append(cv2.pyrDown(gauss[-1], dstsize=sizes[k + 1]))
                laps = []
                for k in range(levels):
                    up = cv2.pyrUp(gauss[k + 1], dstsize=sizes[k])
                    laps.append(cv2.subtract(gauss[k], up))
                base = gauss[-1]
                # the coarsest levels describe brightness, not sharpness: they are
                # averaged instead of "pick the strongest" (that is what added contrast)
                n_avg = 2 if levels >= 4 else (1 if levels >= 2 else 0)
                if pyr_fused is None:
                    pyr_fused = laps
                    pyr_best = [cv2.GaussianBlur(cv2.cvtColor(cv2.absdiff(L, 0.0), cv2.COLOR_RGB2GRAY), (0, 0), 1.0) for L in laps]
                    pyr_base = base
                else:
                    for k, L in enumerate(laps):
                        if k >= levels - n_avg:
                            pyr_fused[k] = cv2.add(pyr_fused[k], L)
                            continue
                        en = cv2.GaussianBlur(cv2.cvtColor(cv2.absdiff(L, 0.0), cv2.COLOR_RGB2GRAY), (0, 0), 1.0)
                        m = cv2.compare(en, pyr_best[k], cv2.CMP_GT)
                        cv2.copyTo(L, m, pyr_fused[k])
                        pyr_best[k] = cv2.max(en, pyr_best[k])
                    pyr_base = cv2.add(pyr_base, base)
                del gauss, laps

        results = {}
        if 'A' in s.methods:
            w3 = cv2.merge([accAw, accAw, accAw])
            resA = cv2.divide(accA, w3)
            results['A'] = self._to16(dev.down(resA))
            del accA, accAw
        if 'C' in s.methods:
            inv_n = (1.0 / n,) * 3 + (0,)
            img = cv2.multiply(pyr_base, inv_n)
            for k in range(levels - 1, -1, -1):
                L = cv2.multiply(pyr_fused[k], inv_n) if k >= levels - n_avg else pyr_fused[k]
                img = cv2.add(cv2.pyrUp(img, dstsize=sizes[k]), L)
            # no value darker/brighter than what the frames themselves have at that pixel
            img = cv2.min(cv2.max(img, pyr_min), pyr_max)
            if linear:
                img = cv2.pow(cv2.max(img, 0.0), 2.2)
            results['C'] = self._to16(dev.down(img))
            del pyr_fused, pyr_best, pyr_base, pyr_min, pyr_max

        # ---------------- depth map
        self._tick(0.86, tr('depth_calc'))
        idx_h = dev.down(idx)
        conf_h = dev.down(best)
        depth = refine_depth(idx_h, conf_h, n, s.smoothing * s.scale ** 0.5)
        if self.preview is not None:
            ds = cv2.resize(depth, self._pv_size, interpolation=cv2.INTER_AREA)
            self.preview({'final_depth': fs_io.colorize_depth(ds, n), 'composite': self._pv_comp,
                          'i': n - 1, 'n': n})

        # ---------------- pass 3: method B
        if 'B' in s.methods:
            d = dev.up(depth)
            accB = accBw = None
            for i in range(n):
                self._tick(0.88 + 0.11 * i / n, tr('compose_b', i=i + 1, n=n))
                dd = cv2.absdiff(d, float(i))
                wgt = cv2.max(cv2.addWeighted(dd, -1.0, dd, 0.0, 1.0), 0.0)
                if cv2.countNonZero(wgt) == 0:
                    continue
                wgt = cv2.GaussianBlur(wgt, (0, 0), 0.7)
                img_f = cv2.multiply(dev.up(np.load(frame_paths[i])), (1 / 65535.0,) * 3 + (0,), dtype=cv2.CV_32F)
                w3 = cv2.merge([wgt, wgt, wgt])
                c_ = cv2.multiply(img_f, w3)
                accB = c_ if accB is None else cv2.add(accB, c_)
                accBw = wgt if accBw is None else cv2.add(accBw, wgt)
            accBw = cv2.max(accBw, 1e-6)
            resB = cv2.divide(accB, cv2.merge([accBw, accBw, accBw]))
            results['B'] = self._to16(dev.down(resB))

        self._tick(1.0, tr('done'))
        return StackResult(frames=frame_paths, source_paths=paths, results=results,
                           depth=depth, confidence=conf_h, is_linear=linear,
                           source_kind=kind, reference_path=paths[ref],
                           cache_dir=cache, gpu_used=dev.gpu, log=log)

    def _send_preview(self, warped, m, idx, i, n, linear, out_w, out_h, dev):
        """Small images for the live view: current frame with its in-focus
        areas in green, the depth map being built, and the running stack."""
        if i == 0:
            sc = min(1.0, 900.0 / max(out_w, out_h))
            self._pv_size = (max(int(out_w * sc), 1), max(int(out_h * sc), 1))
            self._pv_comp = None
        size = self._pv_size
        fr = fs_io.to_display8(dev.down(cv2.resize(warped, size, interpolation=cv2.INTER_AREA)), linear)
        if m is None:
            msk = np.ones(fr.shape[:2], bool)
        else:
            msk = dev.down(cv2.resize(m, size, interpolation=cv2.INTER_AREA)) > 100
        if self._pv_comp is None:
            self._pv_comp = fr.copy()
        else:
            self._pv_comp[msk] = fr[msk]
        ov = fr.copy()
        ov[msk] = (ov[msk] * 0.45 + np.array([40, 255, 60]) * 0.55).astype(np.uint8)
        dep = fs_io.colorize_depth(dev.down(cv2.resize(idx, size, interpolation=cv2.INTER_NEAREST)), n)
        self.preview({'frame': ov, 'depth': dep, 'composite': self._pv_comp.copy(), 'i': i, 'n': n})

    @staticmethod
    def _to16(a):
        return np.clip(a * 65535.0 + 0.5, 0, 65535).astype(np.uint16)
