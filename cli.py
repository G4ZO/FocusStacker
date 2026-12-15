"""Command-line focus stacking.

  python cli.py C:\\photos\\stack\\*.ARW -o C:\\photos\\out\\bug --methods B C
"""
import argparse
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine
import i18n
i18n.set_lang('en')
import fs_io


def main():
    ap = argparse.ArgumentParser(description='Focus stacking')
    ap.add_argument('inputs', nargs='+', help='files or a pattern (*.ARW)')
    ap.add_argument('-o', '--out', required=True, help='output base name (no extension)')
    ap.add_argument('--methods', nargs='+', default=['B', 'C'], choices=['A', 'B', 'C'])
    ap.add_argument('--radius', type=float, default=6)
    ap.add_argument('--smoothing', type=float, default=4)
    ap.add_argument('--reference', default='middle', choices=['first', 'middle', 'last'])
    ap.add_argument('--no-align', action='store_true')
    ap.add_argument('--no-crop', action='store_true')
    ap.add_argument('--local-align', action='store_true', help='local (non-rigid) alignment')
    ap.add_argument('--no-exposure', action='store_true')
    ap.add_argument('--cpu', action='store_true', help='no GPU')
    ap.add_argument('--scale', type=float, default=1.0)
    ap.add_argument('--tiff', action='store_true', help='also write a 16-bit TIFF')
    ap.add_argument('--keep-cache', action='store_true')
    a = ap.parse_args()

    paths = []
    for p in a.inputs:
        paths += sorted(glob.glob(p)) if any(c in p for c in '*?') else [p]
    paths = [p for p in paths if os.path.splitext(p)[1].lower() in fs_io.ALL_EXT]
    paths.sort()
    s = engine.Settings(methods=tuple(a.methods), radius=a.radius, smoothing=a.smoothing,
                        align=not a.no_align, reference=a.reference, crop=not a.no_crop,
                        normalize_exposure=not a.no_exposure, use_gpu=not a.cpu, scale=a.scale,
                        local_align=a.local_align)
    t0 = time.time()

    def prog(f, m):
        print(f'\r[{int(f * 100):3d}%] {m:<60}', end='', flush=True)

    r = engine.FocusStacker(s, prog).run(paths)
    print()
    for line in r.log:
        print(line)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    for m, img in r.results.items():
        for p in fs_io.export_result(img, r.is_linear, r.source_kind, f'{a.out}_{m}',
                                     r.reference_path, also_tiff=a.tiff):
            print('saved:', p)
    fs_io.write_depth_map(a.out + '_depth.png', r.depth, len(paths))
    print('saved:', a.out + '_depth.png')
    print(f'time: {time.time() - t0:.1f} s')
    if not a.keep_cache:
        r.cleanup()


if __name__ == '__main__':
    main()
