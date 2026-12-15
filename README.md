# Focus Stacker

A focus stacking application for Windows: alignment and scale matching, depth map, three merge methods, manual brush retouching, and export in the same format as the source files.

## Download
Get the installer, `FocusStacker-Setup.exe`, from the [Releases](https://github.com/G4ZO/FocusStacker/releases) page.

The installer is not digitally signed. Windows SmartScreen may warn about it: click **More info** and then **Run anyway**. On computers with **Smart App Control** turned on it may be blocked. In that case, run from source (below).

## Running from source
1. Install the **Python install manager** from [python.org/downloads](https://www.python.org/downloads/). You don't need to add it to PATH.
2. If you downloaded a ZIP, **before extracting** it: right-click the ZIP > Properties > check **Unblock** > OK. Otherwise Smart App Control blocks the `.bat` files.
3. Extract the folder and double-click `install.bat`. Installation takes a few minutes. At the end it reports whether the GPU is available (`OpenCL ... True`).
4. Start the program with `run.bat`. If something doesn't work, `run_debug.bat` shows the error messages.

**Shortcut with the icon:** run `create_shortcuts.bat` to create a "Focus Stacker" shortcut on the Desktop and in the Start menu. The shortcut works even with Smart App Control on.

**Building the installer (EXE):** run `build_installer.bat`. It builds `dist\FocusStacker\FocusStacker.exe` and then the installer `Output\FocusStacker-Setup.exe` with Inno Setup (if Inno Setup isn't installed, the script installs it with winget). An EXE you build yourself isn't digitally signed, so Smart App Control blocks it on computers where it is on. To run it there, sign it with a code-signing certificate.

## Usage
1. **Tabs:** each tab at the top is a separate focus stack with its own files, result and retouches. **+** opens an empty tab, and ✓ marks a tab that has already been processed.
   - The file list shows only the current tab's files. Click a file to view it. **Remove** (or Delete) takes a file off the list; the file itself is not deleted.
   - **Multiple focus stacks:** when this option is on, files are split into tabs by capture time (from EXIF). The gap between stacks is set automatically, or you can choose 1 to 15 seconds.
   - Each tab remembers its own state: the view, the source image, the zoom and brush mode. The × for closing a tab appears when the mouse is over it.
   - **Run** processes the current tab, and **Run all tabs** processes all of them in sequence. **Export all stacks** saves the results of every tab to one folder.
2. **Add images:** drag files or a folder onto the window, or click "Add…". Supported: RAW (Sony ARW, as well as NEF, CR2/CR3, RAF, DNG and more), JPEG, TIFF and PNG. All images in a stack must be the same type.
3. **Choose methods** and click **Run**. A live preview is shown while it runs: the current image with its sharpest areas highlighted in green, the depth map as it is built, and the stack so far. Start with "Processing size 25%" to test settings quickly, then run at 100%.
   - **Local alignment** (optional) fixes small distortions and movements that differ across the image, such as handheld shooting or a live subject that moves slightly. It is not needed for a steady stack on a tripod or rail.
4. **Compare** the results, the depth map and the source images with the "Show" box.
5. **Retouch manually:** turn on "Brush mode" (key B). The view splits in two: the stack you're editing on the left, and the source image for the brush on the right. Zoom, panning and the brush circle are synced between both sides, and you can paint on either one.
   - Next to the cursor you see the number of the image that area was taken from (for example #7).
   - **Choosing the source:** click a file in the file list, use **↑ / ↓**, or **Ctrl+click** an area to pick the image where it is sharpest automatically.
   - Set the brush size with the slider, the **− / +** buttons (hold to change faster) or the **[ / ]** keys.
   - You can use another result as the source, for example fix B with pieces from C.
   - **Ctrl+Z / Ctrl+Y** undo and redo. Right-drag pans, and the mouse wheel zooms.
6. **Export** (Ctrl+E) the result currently shown. The file name includes the first and last image and the number of images, for example `DSC00001-DSC00019_19img_C.jpg`.

**Language:** choose English or Hebrew in the "Language" menu. All settings, including brush size, hardness and opacity, are kept between sessions.

## Methods
| Method | When to use |
|---|---|
| **A – Weighted average** | Natural colors and contrast. The result is softer. |
| **B – Depth map** | Continuous surfaces; preserves color and smooth backgrounds well. Sensitive at overlapping edges. |
| **C – Pyramid** | Hair, bristles, overlapping edges and complex structures. Slightly higher contrast, sometimes halos. |

In most cases, run B and C, pick one as the base and retouch it using the other.

**Radius** is the size of the area where sharpness is measured. If you see halos or noise, increase it. If fine details get lost, decrease it. **Smoothing** cleans up the depth map; high values erase small details.

## Export
| Source | Output |
|---|---|
| RAW (ARW) | **Linear DNG**: ARW can't be written, since it's Sony's proprietary format. The file stays linear, so you can freely edit it in Lightroom / Camera Raw (exposure, white balance and more). 16-bit TIFF export is also available. |
| JPEG | JPEG at quality 95, with the source's EXIF and color profile. |
| TIFF / PNG | The same format, 16-bit. |

## Performance
- **GPU:** computation runs through OpenCL, which works on NVIDIA, AMD and Intel with an up-to-date driver. If it isn't available, the program falls back to the CPU and uses all cores.
- **Memory:** memory use does not depend on the number of images. At 61 MP you need about 10–14 GB of RAM with all three methods selected. If you don't have enough, deselect one method.
- **Disk:** aligned images are stored temporarily in the TEMP folder so manual retouching works. That's about 370 MB per image at 61 MP; the folder is deleted when you close the program or run a new stack.

## Command line (batch processing)
```
.venv\Scripts\python cli.py "D:\stack\*.ARW" -o D:\out\bug --methods B C --tiff
```
`python cli.py -h` lists all options.

## Files
- `engine.py`: alignment, depth map and merge methods.
- `fs_io.py`: reading and writing (RAW, JPEG, TIFF, DNG).
- `retouch.py`: the brush and undo/redo.
- `app.py`: the user interface.
- `stacks.py`: splitting files into stacks by capture time.
- `i18n.py`: English and Hebrew interface strings.
- `theme.py`: styling (colors and style).
- `icon.ico`, `icon.png`: the icon.
- `installer.iss`: installer settings.
- `cli.py`: command line.

## License
[MIT](LICENSE)
