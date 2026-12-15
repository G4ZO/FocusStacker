"""Split a list of photos into separate focus stacks by capture time.

Within one focus-bracketing burst the shots come at a steady rhythm; between
stacks there is a clearly longer pause. A gap counts as a new stack when it is
much longer than the typical gap inside the burst (or longer than a fixed
number of seconds, if the user sets one).
"""
import os
import datetime


def _parse(dt, sub=None):
    try:
        t = datetime.datetime.strptime(str(dt).strip('\x00 ')[:19], '%Y:%m:%d %H:%M:%S').timestamp()
    except (ValueError, TypeError):
        return None
    if sub:
        try:
            s = str(sub).strip('\x00 ')
            t += float('0.' + s) if s.isdigit() else 0.0
        except ValueError:
            pass
    return t


def capture_time(path):
    """Capture time in seconds (EXIF DateTimeOriginal + sub-seconds), else file time."""
    t = None
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in ('.jpg', '.jpeg', '.tif', '.tiff', '.png'):
            from PIL import Image
            with Image.open(path) as im:
                ex = im.getexif()
                sub = ex.get_ifd(0x8769)
                t = _parse(sub.get(36867) or ex.get(306), sub.get(37521) or sub.get(37520))
        if t is None:
            import tifffile      # ARW, NEF, DNG, CR2... are TIFF based
            with tifffile.TiffFile(path) as tf:
                tags = tf.pages[0].tags
                exif = tags['ExifTag'].value if 'ExifTag' in tags else {}
                t = _parse(exif.get('DateTimeOriginal') or (tags['DateTime'].value if 'DateTime' in tags else None),
                           exif.get('SubsecTimeOriginal'))
    except Exception:
        t = None
    if t is None:
        try:
            t = os.path.getmtime(path)
        except OSError:
            t = 0.0
    return t


def split_stacks(paths, gap_seconds=0.0, times=None):
    """Returns a list of stacks (lists of paths), each sorted by time then name.

    gap_seconds = 0 -> automatic threshold.
    """
    if not paths:
        return []
    if times is None:
        times = {p: capture_time(p) for p in paths}
    order = sorted(paths, key=lambda p: (times[p], os.path.basename(p).lower()))
    gaps = [times[b] - times[a] for a, b in zip(order, order[1:])]
    if gap_seconds and gap_seconds > 0:
        thr = gap_seconds
    else:
        pos = sorted(g for g in gaps if g > 0)
        typical = pos[len(pos) // 4] if pos else 1.0       # a low quantile = rhythm inside a burst
        thr = max(2.0, typical * 4.0)
    stacks, cur = [], [order[0]]
    for p, g in zip(order[1:], gaps):
        if g > thr:
            stacks.append(cur)
            cur = []
        cur.append(p)
    stacks.append(cur)
    return [sorted(st, key=lambda p: os.path.basename(p).lower()) for st in stacks]
