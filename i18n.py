"""English / Hebrew interface strings. tr('key', **kw)."""

LANG = 'en'

S = {
    # engine / io
    'need2': ('צריך לפחות 2 תמונות', 'At least 2 images are needed'),
    'mixed': ('כל התמונות בערימה צריכות להיות מאותו סוג (RAW או JPEG וכו׳)',
              'All images in a stack must be the same type (RAW, JPEG...)'),
    'device': ('מעבד: {d}', 'Processing on: {d}'),
    'n_images': ('{n} תמונות, סוג: {k}', '{n} images, type: {k}'),
    'align_read': ('יישור: קורא {f}', 'Alignment: reading {f}'),
    'align_step': ('יישור: {i}/{n}', 'Alignment: {i}/{n}'),
    'align_fail': ('אזהרה: היישור של תמונה {i} לא התכנס, היא נשארת במקום',
                   'Warning: alignment of image {i} did not converge, left in place'),
    'odd_motion': ('אזהרה: תזוזה חריגה בתמונה {i}, כדאי לבדוק אותה',
                   'Warning: unusual movement in image {i}, check it'),
    'expo': ('תיקון חשיפה: {a:.3f}–{b:.3f}', 'Exposure correction: {a:.3f}–{b:.3f}'),
    'processing': ('מעבד {i}/{n}: {f}', 'Processing {i}/{n}: {f}'),
    'depth_calc': ('מחשב מפת עומק', 'Computing depth map'),
    'compose_b': ('מרכיב לפי מפת עומק {i}/{n}', 'Composing from depth map {i}/{n}'),
    'done': ('סיום', 'Done'),
    'unsupported': ('סוג קובץ לא נתמך: {p}', 'Unsupported file type: {p}'),
    'need_rawpy': ('כדי לקרוא RAW צריך את החבילה rawpy (pip install rawpy)',
                   'Reading RAW needs the rawpy package (pip install rawpy)'),
    'cant_read': ('לא הצלחתי לקרוא: {p}', 'Could not read: {p}'),
    'method_A': ('ממוצע משוקלל', 'Weighted average'),
    'method_B': ('מפת עומק', 'Depth map'),
    'method_C': ('פירמידה', 'Pyramid'),
    # app
    'files': ('קבצים', 'Files'),
    'add': ('הוסף…', 'Add…'),
    'remove': ('הסר', 'Remove'),
    'clear': ('נקה', 'Clear'),
    'files_hint': ('לחיצה על קובץ בוחרת אותו כמקור למכחול', 'Click a file to use it as the brush source'),
    'settings': ('הגדרות', 'Settings'),
    'methods': ('שיטות:', 'Methods:'),
    'radius': ('רדיוס:', 'Radius:'),
    'smoothing': ('החלקה:', 'Smoothing:'),
    'reference': ('תמונת ייחוס:', 'Reference image:'),
    'ref_middle': ('אמצעית', 'Middle'),
    'ref_first': ('ראשונה', 'First'),
    'ref_last': ('אחרונה', 'Last'),
    'proc_size': ('גודל עיבוד:', 'Processing size:'),
    'size_100': ('100% (מלא)', '100% (full)'),
    'size_50': ('50% (תצוגה מקדימה)', '50% (preview)'),
    'size_25': ('25% (מהיר)', '25% (fast)'),
    'align': ('יישור והתאמת גודל', 'Align and scale'),
    'crop': ('חיתוך שוליים', 'Crop edges'),
    'expo_cb': ('השוואת חשיפה', 'Equalize exposure'),
    'gpu': ('האצת GPU (OpenCL)', 'GPU acceleration (OpenCL)'),
    'run': ('▶  הרץ', '▶  Run'),
    'cancel': ('בטל', 'Cancel'),
    'stack_dock': ('ערימה', 'Stack'),
    'result_dock': ('תוצאה ותיקון', 'Result & retouch'),
    'view': ('תצוגה', 'View'),
    'show': ('הצג:', 'Show:'),
    'src_frame': ('תמונת מקור:', 'Source image:'),
    'fit': ('התאם לחלון', 'Fit'),
    'retouch': ('תיקון ידני', 'Retouching'),
    'brush_mode': ('מצב מכחול (B)', 'Brush mode (B)'),
    'source': ('מקור:', 'Source:'),
    'brush_size': ('גודל מכחול:', 'Brush size:'),
    'hardness': ('קשיחות:', 'Hardness:'),
    'opacity': ('אטימות:', 'Opacity:'),
    'undo': ('בטל פעולה', 'Undo'),
    'redo': ('בצע שוב', 'Redo'),
    'retouch_help': ('במצב מכחול המסך מתחלק לשניים: משמאל התוצאה, מימין המקור. אפשר לצבוע בשני הצדדים. '
                     'Ctrl+קליק בוחר את התמונה החדה בנקודה. ↑↓ מחליפים תמונת מקור, [ ] משנים גודל מכחול, '
                     'גלגלת לזום, לחצן ימני לגרירה.',
                     'In brush mode the screen is split: result on the left, source on the right. You can paint on '
                     'either side. Ctrl+click picks the sharpest image at that point. ↑↓ change the source image, '
                     '[ ] change brush size, wheel zooms, right button pans.'),
    'export': ('ייצוא', 'Export'),
    'also_tiff': ('גם TIFF של 16 ביט', 'Also 16-bit TIFF'),
    'also_depth': ('גם מפת עומק (PNG)', 'Also depth map (PNG)'),
    'export_btn': ('ייצא את התוצאה…', 'Export result…'),
    'format': ('פורמט: {f}', 'Format: {f}'),
    'fmt_raw': ('DNG ליניארי (נפתח ב־Lightroom / Camera Raw)', 'Linear DNG (opens in Lightroom / Camera Raw)'),
    'fmt_jpeg': ('JPEG (עם ה־EXIF של המקור)', 'JPEG (with the source EXIF)'),
    'fmt_tiff': ('TIFF 16 ביט', '16-bit TIFF'),
    'fmt_png': ('PNG', 'PNG'),
    'n_files': ('{n} קבצים', '{n} files'),
    'pick_images': ('בחר תמונות לערימה', 'Choose images for the stack'),
    'images_filter': ('תמונות', 'Images'),
    'need2_msg': ('צריך לפחות 2 תמונות. גרור קבצים או תיקייה לחלון.',
                  'At least 2 images are needed. Drag files or a folder onto the window.'),
    'unsaved_run': ('יש תיקונים שלא יוצאו. להמשיך ולמחוק אותם?',
                    'There are retouches that were not exported. Continue and discard them?'),
    'unsaved_exit': ('יש תיקונים שלא יוצאו. לצאת בכל זאת?',
                     'There are retouches that were not exported. Quit anyway?'),
    'cancelled': ('בוטל', 'Cancelled'),
    'error': ('שגיאה', 'Error'),
    'export_error': ('שגיאה בייצוא', 'Export error'),
    'result_x': ('תוצאה {m} – {name}', 'Result {m} – {name}'),
    'depth_map': ('מפת עומק', 'Depth map'),
    'source_view': ('תמונת מקור', 'Source image'),
    'src_from_list': ('תמונה מהרשימה / מהמחוון', 'Image from the list / slider'),
    'result_m': ('תוצאה {m}', 'Result {m}'),
    'ready': ('מוכן', 'Ready'),
    'pixel_info': ('x={x} y={y}   תמונה חדה: {f}', 'x={x} y={y}   sharpest image: {f}'),
    'same_src': ('המקור והיעד זהים – בחר מקור אחר', 'Source and target are the same – pick another source'),
    'choose_result': ('בחר בתצוגה את התוצאה שברצונך לייצא.', 'Select the result to export in the view list.'),
    'saved': ('נשמר:', 'Saved:'),
    'language': ('שפה / Language', 'Language / שפה'),
    'lang_restart': ('השפה תשתנה בהפעלה הבאה של התוכנה.', 'The language will change the next time the program starts.'),
    'live_frame': ('התמונה הנוכחית – בירוק: האזורים שבהם היא החדה ביותר עד עכשיו',
                   'Current image – green: areas where it is the sharpest so far'),
    'live_depth': ('מפת העומק נבנית', 'Depth map being built'),
    'live_comp': ('הערימה עד עכשיו', 'Stack so far'),
    'live_title': ('תמונה {i} מתוך {n}', 'Image {i} of {n}'),
    'live_final': ('מפת עומק סופית (אחרי ניקוי)', 'Final depth map (cleaned)'),
    'left_result': ('תוצאה (עריכה)', 'Result (editing)'),
    'right_source': ('מקור: {s}', 'Source: {s}'),
}


def set_lang(lang):
    global LANG
    LANG = 'en' if lang == 'en' else 'he'


def tr(key, **kw):
    v = S.get(key)
    if v is None:
        return key
    s = v[1] if LANG == 'en' else v[0]
    return s.format(**kw) if kw else s


def method_name(m):
    return tr('method_' + m)
