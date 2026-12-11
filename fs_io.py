"""Image input/output for the focus stacker.

Internal working format: RGB, uint16 (0..65535).
 - RAW files are developed to *linear* sRGB (gamma 1.0) so the result can be
   exported as a linear DNG that Lightroom / Camera Raw can still edit.
 - JPEG / TIFF / PNG keep their own (gamma-encoded) values.
"""
import os
import datetime
import numpy as np
import cv2

from i18n import tr

RAW_EXT = {'.arw', '.srf', '.sr2', '.dng', '.nef', '.nrw', '.cr2', '.cr3',
           '.raf', '.orf', '.rw2', '.pef', '.srw', '.3fr', '.iiq'}
JPEG_EXT = {'.jpg', '.jpeg'}
TIFF_EXT = {'.tif', '.tiff'}
PNG_EXT = {'.png'}
ALL_EXT = RAW_EXT | JPEG_EXT | TIFF_EXT | PNG_EXT


def kind_of(path):
    e = os.path.splitext(path)[1].lower()
    if e in RAW_EXT:
        return 'raw'
    if e in JPEG_EXT:
        return 'jpeg'
    if e in TIFF_EXT:
        return 'tiff'
    if e in PNG_EXT:
        return 'png'
    raise ValueError(tr('unsupported', p=path))


def _rawpy():
    try:
        import rawpy
        return rawpy
    except ImportError as e:
        raise RuntimeError(tr('need_rawpy')) from e


def load_image(path, half_size=False):
    """Returns (rgb uint16 HxWx3, is_linear)."""
    k = kind_of(path)
    if k == 'raw':
        rawpy = _rawpy()
        with rawpy.imread(path) as raw:
            rgb = raw.postprocess(
                use_camera_wb=True, no_auto_bright=True, output_bps=16,
                gamma=(1, 1), output_color=rawpy.ColorSpace.sRGB,
                half_size=half_size)
        return np.ascontiguousarray(rgb), True
    if k == 'jpeg':
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            if half_size:
                im.draft('RGB', (im.width // 2, im.height // 2))
            im = ImageOps.exif_transpose(im).convert('RGB')
            a = np.asarray(im)
        return a.astype(np.uint16) * 257, False
    if k == 'tiff':
        import tifffile
        a = tifffile.imread(path)
    else:
        a = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if a is not None and a.ndim == 3:
            a = cv2.cvtColor(a, cv2.COLOR_BGRA2RGB if a.shape[2] == 4 else cv2.COLOR_BGR2RGB)
    if a is None:
        raise RuntimeError(tr('cant_read', p=path))
    if a.ndim == 2:
        a = np.dstack([a, a, a])
    a = a[..., :3]
    if a.dtype == np.uint8:
        a = a.astype(np.uint16) * 257
    elif a.dtype != np.uint16:
        a = np.clip(a.astype(np.float32) / max(float(a.max()), 1e-9) * 65535, 0, 65535).astype(np.uint16)
    if half_size:
        a = cv2.resize(a, (a.shape[1] // 2, a.shape[0] // 2), interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(a), False


# ---------------------------------------------------------------- display / gamma
_SRGB_LUT16 = None
_SRGB_LUT8 = None


def _srgb_curve(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def linear_to_srgb16(a):
    global _SRGB_LUT16
    if _SRGB_LUT16 is None:
        x = np.arange(65536, dtype=np.float64) / 65535
        _SRGB_LUT16 = np.round(_srgb_curve(x) * 65535).astype(np.uint16)
    return _SRGB_LUT16[a]


def to_display8(a, linear):
    """uint16 RGB -> uint8 RGB for the screen."""
    global _SRGB_LUT8
    if linear:
        if _SRGB_LUT8 is None:
            x = np.arange(65536, dtype=np.float64) / 65535
            _SRGB_LUT8 = np.round(_srgb_curve(x) * 255).astype(np.uint8)
        return _SRGB_LUT8[a]
    return (a >> 8).astype(np.uint8)


# ---------------------------------------------------------------- metadata
def read_raw_metadata(path):
    """Make/Model/date from a TIFF-based RAW (ARW, NEF, DNG, CR2...)."""
    meta = {}
    try:
        import tifffile
        with tifffile.TiffFile(path) as tf:
            tags = tf.pages[0].tags
            for name in ('Make', 'Model', 'DateTime'):
                if name in tags:
                    meta[name] = str(tags[name].value).strip('\x00 ')
    except Exception:
        pass
    return meta


# ---------------------------------------------------------------- writers
# XYZ(D65) -> linear sRGB. The developed RAW data is linear sRGB, so this is the
# "camera" colour matrix that tells Lightroom how to interpret it.
_XYZ_TO_SRGB = np.array([[3.2404542, -1.5371385, -0.4985314],
                         [-0.9692660, 1.8760108, 0.0415560],
                         [0.0556434, -0.2040259, 1.0572252]])


def _srational(vals, den=10000):
    out = []
    for v in vals:
        out += [int(round(v * den)), den]
    return out


def write_linear_dng(path, rgb16, meta=None):
    """Write a demosaiced, linear DNG (PhotometricInterpretation = LinearRaw)."""
    import tifffile
    meta = meta or {}
    h, w = rgb16.shape[:2]
    model = (meta.get('Make', '') + ' ' + meta.get('Model', '')).strip() or 'Focus Stack'
    extratags = [
        (50706, 'B', 4, (1, 4, 0, 0), True),           # DNGVersion
        (50707, 'B', 4, (1, 1, 0, 0), True),           # DNGBackwardVersion
        (50708, 's', 0, model + ' (focus stack)', True),  # UniqueCameraModel
        (50721, '2i', 9, _srational(_XYZ_TO_SRGB.flatten()), True),  # ColorMatrix1
        (50778, 'H', 1, 21, True),                     # CalibrationIlluminant1 = D65
        (50728, '2I', 3, (1, 1, 1, 1, 1, 1), True),    # AsShotNeutral (already balanced)
        (50717, 'I', 1, 65535, True),                  # WhiteLevel
        (50714, 'I', 1, 0, True),                      # BlackLevel
        (50730, '2i', 1, (0, 1), True),                # BaselineExposure
    ]
    if meta.get('Make'):
        extratags.append((271, 's', 0, meta['Make'], True))
    if meta.get('Model'):
        extratags.append((272, 's', 0, meta['Model'], True))
    dt = meta.get('DateTime') or datetime.datetime.now().strftime('%Y:%m:%d %H:%M:%S')
    extratags.append((306, 's', 0, dt, True))
    # Written as RGB (so no ExtraSamples tag is added), then the photometric
    # tag is switched to LinearRaw in place.
    tifffile.imwrite(path, np.ascontiguousarray(rgb16, dtype=np.uint16),
                     photometric='rgb', planarconfig='contig',
                     subfiletype=0, software='FocusStacker',
                     extratags=extratags, metadata=None)
    with tifffile.TiffFile(path, mode='r+b') as tf:
        tf.pages[0].tags[262].overwrite(34892)


def write_tiff16(path, rgb16):
    import tifffile
    tifffile.imwrite(path, np.ascontiguousarray(rgb16, dtype=np.uint16),
                     photometric='rgb', compression='zlib', software='FocusStacker',
                     metadata=None)


def write_jpeg(path, rgb16, exif_source=None, quality=95):
    from PIL import Image
    a8 = ((rgb16.astype(np.uint32) + 128) // 257).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(a8, 'RGB')
    kw = dict(quality=quality, subsampling=0, optimize=False)
    if exif_source:
        try:
            with Image.open(exif_source) as src:
                ex = src.getexif()
                ex[0x0112] = 1          # orientation already applied
                kw['exif'] = ex.tobytes()
                icc = src.info.get('icc_profile')
                if icc:
                    kw['icc_profile'] = icc
        except Exception:
            pass
    im.save(path, 'JPEG', **kw)


def export_result(rgb16, is_linear, source_kind, out_base, reference_path=None,
                  also_tiff=False):
    """Write the result in the same type as the source files. Returns written paths."""
    written = []
    if source_kind == 'raw':
        p = out_base + '.dng'
        write_linear_dng(p, rgb16, read_raw_metadata(reference_path) if reference_path else None)
        written.append(p)
        if also_tiff:
            p = out_base + '.tif'
            write_tiff16(p, linear_to_srgb16(rgb16))
            written.append(p)
    elif source_kind == 'jpeg':
        p = out_base + '.jpg'
        write_jpeg(p, rgb16, reference_path)
        written.append(p)
        if also_tiff:
            p = out_base + '.tif'
            write_tiff16(p, rgb16)
            written.append(p)
    elif source_kind == 'tiff':
        p = out_base + '.tif'
        write_tiff16(p, linear_to_srgb16(rgb16) if is_linear else rgb16)
        written.append(p)
    else:
        p = out_base + '.png'
        cv2.imwrite(p, cv2.cvtColor(rgb16, cv2.COLOR_RGB2BGR))
        written.append(p)
    return written


def write_depth_map(path, depth, n_frames):
    d = np.clip(depth / max(n_frames - 1, 1), 0, 1)
    cv2.imwrite(path, (d * 65535).astype(np.uint16))


def colorize_depth(depth, n_frames):
    d = np.clip(depth / max(n_frames - 1, 1) * 255, 0, 255).astype(np.uint8)
    return cv2.cvtColor(cv2.applyColorMap(d, cv2.COLORMAP_TURBO), cv2.COLOR_BGR2RGB)
