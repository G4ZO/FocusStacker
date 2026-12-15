"""Focus Stacker – desktop app (PySide6)."""
import os
import sys
import traceback

import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import Qt, QThread, Signal, QRectF, QPointF, QSettings, QTimer
from PySide6.QtGui import (QImage, QPainter, QPen, QColor, QKeySequence, QShortcut, QPixmap, QIcon,
                           QAction, QActionGroup, QFont)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout,
    QGroupBox, QListWidget, QPushButton, QCheckBox, QDoubleSpinBox, QComboBox,
    QProgressBar, QPlainTextEdit, QFileDialog, QMessageBox, QSlider, QLabel,
    QGraphicsView, QGraphicsScene, QGraphicsItem, QDockWidget, QAbstractItemView, QSpinBox, QScrollArea,
    QSplitter, QStackedWidget, QSizePolicy, QToolButton, QTabBar, QStyle)

import i18n
from i18n import tr
import engine
import fs_io
import stacks as stacks_mod
import theme
from retouch import RetouchSession

LTR = Qt.LayoutDirection.LeftToRight
RTL = Qt.LayoutDirection.RightToLeft


def resource(name):
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# settings that are remembered between runs: key -> default
PERSIST = {'methods': 'BC', 'multi': False, 'gap': 0.0, 'local_align': False, 'radius': 6.0, 'smoothing': 4.0, 'reference': 0, 'scale': 0,
           'align': True, 'crop': True, 'exposure': True, 'gpu': True,
           'brush_size': 60, 'hardness': 40, 'opacity': 100, 'also_tiff': False, 'also_depth': False}


def file_filter():
    exts = sorted(fs_io.ALL_EXT)
    return tr('images_filter') + ' (' + ' '.join('*' + e for e in exts) + ' ' + \
        ' '.join('*' + e.upper() for e in exts) + ')'


# ====================================================================== image item
def _qimage(arr):
    h, w = arr.shape[:2]
    a = np.ascontiguousarray(arr)
    return QImage(a.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


class ArrayImageItem(QGraphicsItem):
    """Big RGB8 numpy image with a small mip chain for fast zoom-out and
    sub-rectangle updates (for the brush)."""
    LEVELS = (1, 2, 4, 8)

    def __init__(self):
        super().__init__()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.disp = None
        self.mips = {}
        self.w = self.h = 0

    def set_array(self, disp8):
        self.prepareGeometryChange()
        self.disp = np.array(disp8, copy=True, order='C')
        self.h, self.w = self.disp.shape[:2]
        self.mips = {1: _qimage(self.disp)}
        for f in self.LEVELS[1:]:
            sw, sh = max(self.w // f, 1), max(self.h // f, 1)
            self.mips[f] = _qimage(cv2.resize(self.disp, (sw, sh), interpolation=cv2.INTER_AREA))
        self.update()

    def update_region(self, x0, y0, x1, y1, patch8):
        self.disp[y0:y1, x0:x1] = patch8
        for f in self.LEVELS:
            img = self.mips[f]
            if f == 1:
                rx0, ry0, sub = x0, y0, patch8
            else:
                rx0, ry0 = (x0 // f) * f, (y0 // f) * f
                rx1 = min(-(-x1 // f) * f, (self.w // f) * f)
                ry1 = min(-(-y1 // f) * f, (self.h // f) * f)
                if rx1 <= rx0 or ry1 <= ry0:
                    continue
                sub = cv2.resize(self.disp[ry0:ry1, rx0:rx1], ((rx1 - rx0) // f, (ry1 - ry0) // f),
                                 interpolation=cv2.INTER_AREA)
            p = QPainter(img)
            p.drawImage(rx0 // f, ry0 // f, _qimage(sub))
            p.end()
        self.update(QRectF(x0, y0, x1 - x0, y1 - y0))

    def boundingRect(self):
        return QRectF(0, 0, self.w, self.h)

    def paint(self, painter, option, widget=None):
        if self.disp is None:
            return
        lod = option.levelOfDetailFromTransform(painter.worldTransform())
        f = 1
        for cand in self.LEVELS:
            if lod <= 1.0 / cand:
                f = cand
        r = option.exposedRect.intersected(self.boundingRect())
        src = QRectF(r.x() / f, r.y() / f, r.width() / f, r.height() / f)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, lod < 1)
        painter.drawImage(r, self.mips[f], src)


# ====================================================================== viewer
class Viewer(QGraphicsView):
    def __init__(self, win, side):
        super().__init__()
        self.win, self.side = win, side
        self.setLayoutDirection(LTR)
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.item = ArrayImageItem()
        self.scene_.addItem(self.item)
        # brush ring and frame tag are painted on top in screen space
        self._cur = None            # (x, y, radius, show_ring, tag_text)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setBackgroundBrush(QColor(17, 18, 20))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setMouseTracking(True)
        self._painting = False
        self._panning = None

    def set_image(self, disp8, fit=None):
        """fit=None: fit only when the image size changed; True/False: always/never."""
        new_size = self.item.disp is None or self.item.disp.shape != disp8.shape
        self.item.set_array(disp8)
        self.scene_.setSceneRect(self.item.boundingRect())
        if fit or (fit is None and new_size):
            self.fit()

    def clear(self):
        self.item.prepareGeometryChange()
        self.item.disp = None
        self.item.mips = {}
        self.item.w = self.item.h = 0
        self.item.update()
        self._cur = None
        self.viewport().update()

    def fit(self):
        if self.item.disp is not None:
            self.fitInView(self.item.boundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def center_scene(self):
        return self.mapToScene(self.viewport().rect().center())

    def set_cursor_overlay(self, cur):
        self._cur = cur
        self.viewport().update()

    def drawForeground(self, painter, rect):
        if not self._cur:
            return
        x, y, r, ring, text = self._cur
        p = self.mapFromScene(QPointF(x, y))
        rpx = r * self.transform().m11()
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if ring and rpx >= 1:
            for color, width in ((QColor(0, 0, 0, 200), 3.0), (QColor(255, 255, 255), 1.3)):
                painter.setPen(QPen(color, width))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(p), rpx, rpx)
        if text:
            f = QFont(painter.font())
            f.setPointSizeF(7.5)
            f.setBold(True)
            painter.setFont(f)
            fm = painter.fontMetrics()
            tw, th = fm.horizontalAdvance(text) + 8, fm.height() + 2
            off = (rpx * 0.71 if ring else 0) + 10
            box = QRectF(p.x() + off, p.y() + off, tw, th)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(15, 16, 18, 200))
            painter.drawRoundedRect(box, 4, 4)
            painter.setPen(QColor(235, 238, 242))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def wheelEvent(self, e):
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        self.scale(f, f)
        self.win.sync_views(self)
        self.win.mouse_at(self, self.mapToScene(e.position().toPoint()))

    def mousePressEvent(self, e):
        sp = self.mapToScene(e.position().toPoint())
        if e.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._panning = e.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if e.button() == Qt.MouseButton.LeftButton:
            if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.win.pick_frame_at(sp.x(), sp.y())
                return
            if self.win.retouch_active():
                self._painting = True
                self.win.stroke_begin(sp.x(), sp.y())
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        sp = self.mapToScene(e.position().toPoint())
        if self._panning is not None:
            d = e.position() - self._panning
            self._panning = e.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            return
        self.win.mouse_at(self, sp)
        if self._painting:
            self.win.stroke_move(sp.x(), sp.y())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._panning is not None:
            self._panning = None
            self.unsetCursor()
            return
        if self._painting:
            self._painting = False
            self.win.stroke_end()
            return
        super().mouseReleaseEvent(e)

    def leaveEvent(self, e):
        self.win.mouse_left()
        super().leaveEvent(e)


# ====================================================================== live view
class ImagePanel(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setObjectName('caption')
        self.img = QLabel()
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.img.setMinimumSize(120, 90)
        self.img.setStyleSheet('background:#111214; border-radius:10px')
        v.addWidget(self.caption)
        v.addWidget(self.img, 1)
        self._q = None

    def set(self, arr, caption=None):
        if caption is not None:
            self.caption.setText(caption)
        if arr is not None:
            self._q = _qimage(arr)
            self._show()

    def _show(self):
        if self._q is not None:
            self.img.setPixmap(QPixmap.fromImage(self._q).scaled(
                self.img.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._show()


class LiveWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setLayoutDirection(LTR)
        v = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setObjectName('liveTitle')
        v.addWidget(self.title)
        g = QGridLayout()
        self.p_frame, self.p_depth, self.p_comp = ImagePanel(), ImagePanel(), ImagePanel()
        g.addWidget(self.p_frame, 0, 0)
        g.addWidget(self.p_depth, 0, 1)
        g.addWidget(self.p_comp, 1, 0, 1, 2)
        g.setRowStretch(0, 1)
        g.setRowStretch(1, 1)
        v.addLayout(g, 1)

    def retranslate(self):
        self.p_frame.caption.setText(tr('live_frame'))
        self.p_depth.caption.setText(tr('live_depth'))
        self.p_comp.caption.setText(tr('live_comp'))

    def reset(self):
        self.title.setText('')
        self.p_frame.set(None, tr('live_frame'))
        self.p_depth.set(None, tr('live_depth'))
        self.p_comp.set(None, tr('live_comp'))
        for p in (self.p_frame, self.p_depth, self.p_comp):
            p.img.clear()
            p._q = None

    def update_preview(self, d):
        lbl = d.get('stack') or ''
        self.title.setText((lbl + '  ·  ' if lbl else '') + tr('live_title', i=d['i'] + 1, n=d['n']))
        if 'final_depth' in d:
            self.p_depth.set(d['final_depth'], tr('live_final'))
        else:
            self.p_frame.set(d.get('frame'))
            self.p_depth.set(d.get('depth'))
        self.p_comp.set(d.get('composite'))


# ====================================================================== tab bar
class StackTabBar(QTabBar):
    """Tabs whose close button is a plain white × shown only while the mouse is over the tab."""
    closeClicked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self._hover = -1

    def _side(self):
        pos = self.style().styleHint(QStyle.StyleHint.SH_TabBar_CloseButtonPosition, None, self)
        return QTabBar.ButtonPosition(pos)

    def tabInserted(self, index):
        super().tabInserted(index)
        # the × sits inside a small holder with side margins, so it is not glued to the tab edge
        holder = QWidget(self)
        holder.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(8, 0, 8, 0)
        b = QToolButton(holder)
        b.setObjectName('tabclose')
        b.setText('×')
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setAutoRaise(True)
        b.setFixedSize(22, 22)
        sp = b.sizePolicy()
        sp.setRetainSizeWhenHidden(True)
        b.setSizePolicy(sp)
        b.clicked.connect(lambda _=False, h=holder: self._clicked(h))
        b.setVisible(False)
        lay.addWidget(b)
        holder.btn = b
        holder.setFixedSize(22 + 16, 22)
        self.setTabButton(index, self._side(), holder)

    def _clicked(self, holder):
        for i in range(self.count()):
            if self.tabButton(i, self._side()) is holder:
                self.closeClicked.emit(i)
                return

    def _set_hover(self, i):
        if i == self._hover:
            return
        self._hover = i
        for k in range(self.count()):
            h = self.tabButton(k, self._side())
            if h is not None and hasattr(h, 'btn'):
                h.btn.setVisible(k == i)

    def mouseMoveEvent(self, e):
        self._set_hover(self.tabAt(e.position().toPoint()))
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._set_hover(-1)
        super().leaveEvent(e)

    def tabRemoved(self, index):
        super().tabRemoved(index)
        self._hover = -1


# ====================================================================== worker
class Worker(QThread):
    progress = Signal(float, str)
    preview = Signal(object)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, groups, settings, labels=None):
        super().__init__()
        self.groups, self.settings = groups, settings
        self.labels = labels or [''] * len(groups)
        self.stacker = None
        self._cancel = False

    def cancel(self):
        self._cancel = True
        if self.stacker is not None:
            self.stacker.cancel()

    def run(self):
        results, errors = [], []
        G = len(self.groups)
        for gi, paths in enumerate(self.groups):
            if self._cancel:
                break
            label = (f'{gi + 1}/{G}  ' + self.labels[gi]) if G > 1 else ''

            def prog(f, m, gi=gi, label=label):
                self.progress.emit((gi + f) / G, (label + ' · ' if label else '') + m)

            def prev(d, label=label):
                d = dict(d)
                d['stack'] = label
                self.preview.emit(d)

            self.stacker = engine.FocusStacker(self.settings, prog, prev)
            try:
                results.append(self.stacker.run(paths))
            except engine.Cancelled:
                break
            except Exception as ex:
                results.append(None)
                errors.append(f'{label} {ex}\n\n{traceback.format_exc()}')
        results += [None] * (G - len(results))
        if any(r is not None for r in results):
            self.done.emit((results, errors))
        elif self._cancel:
            self.failed.emit(tr('cancelled'))
        else:
            self.failed.emit('\n'.join(errors) or tr('error'))


# ====================================================================== main window
class MainWindow(QMainWindow):
    def __init__(self, qs):
        super().__init__()
        self.setWindowTitle('Focus Stacker')
        self.resize(1600, 950)
        self.qs = qs
        # every tab is one focus stack: its files, its result and its retouching
        self.tabs = [self._new_tab()]
        self.cur_tab = 0
        self.result = None
        self.sessions = {}          # method -> RetouchSession (of the current tab)
        self._run_tabs = []
        self._times = {}            # capture-time cache
        self._previewing = False
        self.worker = None
        self._disp_cache = {}
        self._syncing = False
        self._target = None         # method being retouched

        # central area: split viewers / live view
        self.viewL, self.viewR = Viewer(self, 'L'), Viewer(self, 'R')
        self.hdrL, self.hdrR = QLabel(), QLabel()
        for h in (self.hdrL, self.hdrR):
            h.setAlignment(Qt.AlignmentFlag.AlignCenter)
            h.setObjectName('paneHeader')
        self.paneL, self.paneR = QWidget(), QWidget()
        for pane, hdr, view in ((self.paneL, self.hdrL, self.viewL), (self.paneR, self.hdrR, self.viewR)):
            lay = QVBoxLayout(pane)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(hdr)
            lay.addWidget(view, 1)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setLayoutDirection(LTR)
        self.split.addWidget(self.paneL)
        self.split.addWidget(self.paneR)
        self.paneR.setVisible(False)
        self.hdrL.setVisible(False)
        self.live = LiveWidget()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.split)
        self.stack.addWidget(self.live)
        self.tabbar = StackTabBar()
        self.tabbar.setTabsClosable(False)
        self.tabbar.setExpanding(False)
        self.tabbar.setDocumentMode(True)
        self.tabbar.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.tabbar.setUsesScrollButtons(True)
        self.tabbar.addTab('')
        self.tabbar.currentChanged.connect(self._tab_changed)
        self.tabbar.closeClicked.connect(self._close_tab)
        self.btn_newtab = QToolButton()
        self.btn_newtab.setText('+')
        self.btn_newtab.setObjectName('newtab')
        self.btn_newtab.clicked.connect(lambda: self._add_tab(select=True))
        top = QWidget()
        top.setObjectName('tabRow')
        hl = QHBoxLayout(top)
        hl.setContentsMargins(8, 6, 8, 0)
        hl.setSpacing(4)
        hl.addWidget(self.tabbar)
        hl.addWidget(self.btn_newtab)
        hl.addStretch(1)
        central = QWidget()
        vl = QVBoxLayout(central)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        vl.addWidget(top)
        vl.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        for a in (self.viewL, self.viewR):
            a.horizontalScrollBar().valueChanged.connect(lambda _v, a=a: self.sync_views(a))
            a.verticalScrollBar().valueChanged.connect(lambda _v, a=a: self.sync_views(a))

        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 1)
        self.setAcceptDrops(True)
        self.setWindowIcon(QIcon(resource('icon.ico')))
        self.status = self.statusBar()
        self._docks = []
        self._build_ui()
        self._load_settings()
        self._shortcuts()
        self._refresh_tab_titles()
        self._update_enabled()

    # ---------------------------------------------------------------- tabs
    @property
    def _dirty(self):
        return bool(self.tabs and self.tabs[self.cur_tab]['dirty'])

    @_dirty.setter
    def _dirty(self, v):
        if self.tabs:
            self.tabs[self.cur_tab]['dirty'] = bool(v)

    @staticmethod
    def _new_tab(paths=None):
        return {'paths': sorted(paths or [], key=lambda p: os.path.basename(p).lower()),
                'result': None, 'sessions': {}, 'dirty': False,
                'view': None,        # what was on screen: view, source, frame, zoom, brush mode...
                'disp_cache': {}, 'log': '', 'progress': 0}

    @staticmethod
    def _tab_title(t):
        if not t['paths']:
            return tr('new_stack')
        name = lambda p: os.path.splitext(os.path.basename(p))[0]
        return f"{name(t['paths'][0])} – {name(t['paths'][-1])}  ({len(t['paths'])})"

    def _refresh_tab_titles(self):
        for i, t in enumerate(self.tabs):
            self.tabbar.setTabText(i, ('✓ ' if t['result'] is not None else '') + self._tab_title(t))
            self.tabbar.setTabToolTip(i, '\n'.join(os.path.basename(p) for p in t['paths'][:40]))

    def _add_tab(self, paths=None, select=True):
        self.tabs.append(self._new_tab(paths))
        self.tabbar.blockSignals(True)
        self.tabbar.addTab('')
        self.tabbar.blockSignals(False)
        self._refresh_tab_titles()
        if select:
            self.tabbar.setCurrentIndex(len(self.tabs) - 1)
        self._update_enabled()

    @staticmethod
    def _combo_index(combo, data):
        for k in range(combo.count()):
            if combo.itemData(k) == data:
                return k
        return -1

    def _save_tab_view(self):
        """Remember how the current tab looks, to restore it when coming back."""
        if not (0 <= self.cur_tab < len(self.tabs)):
            return
        t = self.tabs[self.cur_tab]
        t['log'] = self.log.toPlainText()
        t['progress'] = self.prog.value()
        if t['result'] is None or self._previewing:
            return
        t['view'] = {'view': self._view_key(), 'source': self.cmb_source.currentData(),
                     'frame': self.sl_frame.value(), 'transform': self.viewL.transform(),
                     'center': self.viewL.center_scene(), 'retouch': self.cb_retouch.isChecked()}

    def _tab_changed(self, i, save=True):
        if not (0 <= i < len(self.tabs)) or self.worker is not None:
            return
        if save:
            self._save_tab_view()
        self.cb_retouch.setChecked(False)
        self.cur_tab = i
        t = self.tabs[i]
        self.result, self.sessions = t['result'], t['sessions']
        self._disp_cache = t['disp_cache']
        self._previewing = False
        self._show_files()
        self.log.setPlainText(t.get('log', ''))
        self.prog.setValue(int(t.get('progress', 0)))
        if self.result is not None:
            self._load_result(fit=t['view'] is None, state=t['view'])
        else:
            self._show_empty()

    def _close_tab(self, i):
        if self.worker is not None or not (0 <= i < len(self.tabs)):
            return
        t = self.tabs[i]
        if t['dirty'] and QMessageBox.question(self, 'Focus Stacker', tr('unsaved_close_tab')) \
                != QMessageBox.StandardButton.Yes:
            return
        if t['result'] is not None:
            t['result'].cleanup()
        self.tabs.pop(i)
        self.tabbar.blockSignals(True)
        self.tabbar.removeTab(i)
        if not self.tabs:
            self.tabs.append(self._new_tab())
            self.tabbar.addTab('')
        self.tabbar.blockSignals(False)
        self._refresh_tab_titles()
        self.cur_tab = -1
        self._tab_changed(min(self.tabbar.currentIndex(), len(self.tabs) - 1))

    def _show_empty(self):
        self.viewL.clear()
        self.viewR.clear()
        for c in (self.cmb_view, self.cmb_source):
            c.blockSignals(True)
            c.clear()
            c.blockSignals(False)
        self.lbl_frame.setText('-')
        self.lbl_fmt.setText('')
        self._update_enabled()

    def _build_ui(self):
        self._build_left()
        self._build_right()
        self._build_menu()

    # ---------------------------------------------------------------- UI
    def _dock(self, title, widget, area):
        d = QDockWidget(title, self)
        d.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(widget)
        d.setWidget(sc)
        self.addDockWidget(area, d)
        self._docks.append(d)
        return d

    def _build_menu(self):
        m = self.menuBar().addMenu(tr('language'))
        grp = QActionGroup(self)
        for code, name in (('he', 'עברית'), ('en', 'English')):
            a = QAction(name, self)
            a.setCheckable(True)
            a.setChecked(i18n.LANG == code)
            a.triggered.connect(lambda _=False, c=code: self._set_lang(c))
            grp.addAction(a)
            m.addAction(a)

    def _set_lang(self, code):
        if code == i18n.LANG:
            return
        self.qs.setValue('lang', code)
        state = self._ui_state()
        i18n.set_lang(code)
        QApplication.instance().setLayoutDirection(RTL if code == 'he' else LTR)
        for d in self._docks:
            self.removeDockWidget(d)
            d.deleteLater()
        self._docks = []
        self.menuBar().clear()
        self._build_ui()
        self._apply_ui_state(state)
        self.live.retranslate()
        self._refresh_tab_titles()
        self._update_enabled()
        self._update_headers()

    # ---------------------------------------------------------------- state (language switch + persistence)
    def _ui_state(self):
        st = {
            'methods': ''.join(m for m, c in self.cb_methods.items() if c.isChecked()),
            'radius': self.sp_radius.value(), 'smoothing': self.sp_smooth.value(),
            'reference': self.cmb_ref.currentIndex(), 'scale': self.cmb_scale.currentIndex(),
            'align': self.cb_align.isChecked(), 'crop': self.cb_crop.isChecked(),
            'local_align': self.cb_local.isChecked(),
            'exposure': self.cb_expo.isChecked(), 'gpu': self.cb_gpu.isChecked(),
            'brush_size': self.sp_size.value(), 'hardness': self.sl_hard.value(),
            'opacity': self.sl_opac.value(), 'also_tiff': self.cb_tiff.isChecked(),
            'also_depth': self.cb_depth.isChecked(),
            'multi': self.cb_multi.isChecked(), 'gap': self.cmb_gap.currentData() or 0.0,
            'log': self.log.toPlainText(), 'progress': self.prog.value(),
            'view': self.cmb_view.currentIndex(), 'source': self.cmb_source.currentIndex(),
            'frame': self.sl_frame.value(), 'retouch': self.cb_retouch.isChecked(),
        }
        return st

    def _apply_ui_state(self, st):
        self._set_controls(st)
        self._show_files()
        self.log.setPlainText(st.get('log', ''))
        self.prog.setValue(int(st.get('progress', 0)))
        if self.result is not None:
            self._fill_result_widgets(self.result)
            for wdg, key in ((self.cmb_view, 'view'), (self.cmb_source, 'source')):
                wdg.blockSignals(True)
                wdg.setCurrentIndex(int(st.get(key, 0)))
                wdg.blockSignals(False)
            self.sl_frame.blockSignals(True)
            self.sl_frame.setValue(int(st.get('frame', 0)))
            self.sl_frame.blockSignals(False)
            self._frame_changed(self.sl_frame.value(), refresh=False)
            self.cb_retouch.blockSignals(True)
            self.cb_retouch.setChecked(bool(st.get('retouch')))
            self.cb_retouch.blockSignals(False)

    def _set_controls(self, st):
        methods = st['methods'] if any(m in st['methods'] for m in 'ABC') else 'BC'
        for m, c in self.cb_methods.items():
            c.setChecked(m in methods)
        self.sp_radius.setValue(float(st['radius']))
        self.sp_smooth.setValue(float(st['smoothing']))
        self.cmb_ref.setCurrentIndex(int(st['reference']))
        self.cmb_scale.setCurrentIndex(int(st['scale']))
        self.cb_align.setChecked(bool(st['align']))
        self.cb_crop.setChecked(bool(st['crop']))
        self.cb_local.setChecked(bool(st.get('local_align', False)))
        self.cb_expo.setChecked(bool(st['exposure']))
        if self.cb_gpu.isEnabled():
            self.cb_gpu.setChecked(bool(st['gpu']))
        self.sp_size.setValue(int(st['brush_size']))
        self.sl_hard.setValue(int(st['hardness']))
        self.sl_opac.setValue(int(st['opacity']))
        self.cb_tiff.setChecked(bool(st['also_tiff']))
        self.cb_depth.setChecked(bool(st['also_depth']))
        self.cb_multi.blockSignals(True)
        self.cb_multi.setChecked(bool(st.get('multi', False)))
        self.cb_multi.blockSignals(False)
        gi = self.cmb_gap.findData(float(round(float(st.get('gap', 0.0)))))
        self.cmb_gap.setCurrentIndex(max(gi, 0))

    def _qget(self, key, default):
        v = self.qs.value('opt/' + key, default)
        try:
            if isinstance(default, bool):
                return v if isinstance(v, bool) else str(v).lower() in ('true', '1')
            if isinstance(default, int):
                return int(float(v))
            if isinstance(default, float):
                return float(v)
            return str(v)
        except (TypeError, ValueError):
            return default

    def _load_settings(self):
        self._set_controls({k: self._qget(k, d) for k, d in PERSIST.items()})

    def _save_settings(self, keys=None):
        st = self._ui_state()
        for k in (keys or PERSIST):
            self.qs.setValue('opt/' + k, st[k])

    def _build_left(self):
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox(tr('files'))
        gv = QVBoxLayout(g)
        self.files = QListWidget()
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.itemClicked.connect(self._file_clicked)
        gv.addWidget(self.files)
        sc_del = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.files)
        sc_del.setContext(Qt.ShortcutContext.WidgetShortcut)
        sc_del.activated.connect(self.remove_files)
        self.cb_multi = QCheckBox(tr('multi_stacks'))
        self.cb_multi.toggled.connect(self._multi_toggled)
        gv.addWidget(self.cb_multi)
        gw = QWidget(); gl = QHBoxLayout(gw); gl.setContentsMargins(0, 0, 0, 0)
        gl.addWidget(QLabel(tr('gap')))
        self.cmb_gap = QComboBox()
        self.cmb_gap.addItem(tr('auto'), 0.0)
        for sec in range(1, 16):
            self.cmb_gap.addItem(f'{sec}{tr("sec")}', float(sec))
        self.cmb_gap.setMaxVisibleItems(16)
        self.cmb_gap.activated.connect(lambda _: self._save_settings(('gap',)))
        gl.addWidget(self.cmb_gap, 1)
        gv.addWidget(gw)
        hint = QLabel(tr('files_hint'))
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        gv.addWidget(hint)
        hb = QHBoxLayout()
        for text, fn in ((tr('add'), self.add_files), (tr('remove'), self.remove_files),
                         (tr('clear'), self.clear_files)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            hb.addWidget(b)
        gv.addLayout(hb)
        v.addWidget(g, 1)

        g = QGroupBox(tr('settings'))
        f = QFormLayout(g)
        self.cb_methods = {}
        mw = QWidget()
        mvl = QVBoxLayout(mw)
        mvl.setContentsMargins(0, 0, 0, 0)
        for m in 'ABC':
            c = QCheckBox(f'{m} – {i18n.method_name(m)}')
            c.setChecked(m in 'BC')
            self.cb_methods[m] = c
            mvl.addWidget(c)
        f.addRow(tr('methods'), mw)
        self.sp_radius = QDoubleSpinBox(); self.sp_radius.setRange(1, 50); self.sp_radius.setValue(6)
        self.sp_smooth = QDoubleSpinBox(); self.sp_smooth.setRange(0, 30); self.sp_smooth.setValue(4)
        f.addRow(tr('radius'), self.sp_radius)
        f.addRow(tr('smoothing'), self.sp_smooth)
        self.cmb_ref = QComboBox()
        for k in ('middle', 'first', 'last'):
            self.cmb_ref.addItem(tr('ref_' + k), k)
        f.addRow(tr('reference'), self.cmb_ref)
        self.cmb_scale = QComboBox()
        for k, s in (('size_100', 1.0), ('size_50', 0.5), ('size_25', 0.25)):
            self.cmb_scale.addItem(tr(k), s)
        f.addRow(tr('proc_size'), self.cmb_scale)
        self.cb_align = QCheckBox(tr('align')); self.cb_align.setChecked(True)
        self.cb_local = QCheckBox(tr('local_align_cb'))
        self.cb_local.setToolTip(tr('local_align_tip'))
        self.cb_crop = QCheckBox(tr('crop')); self.cb_crop.setChecked(True)
        self.cb_expo = QCheckBox(tr('expo_cb')); self.cb_expo.setChecked(True)
        self.cb_gpu = QCheckBox(tr('gpu')); self.cb_gpu.setChecked(cv2.ocl.haveOpenCL())
        self.cb_gpu.setEnabled(cv2.ocl.haveOpenCL())
        for c in (self.cb_align, self.cb_local, self.cb_crop, self.cb_expo, self.cb_gpu):
            f.addRow(c)
        v.addWidget(g)

        hb = QHBoxLayout()
        self.btn_run = QPushButton(tr('run'))
        self.btn_run.setObjectName('primary')
        self.btn_run.clicked.connect(lambda: self.run_stack())
        self.btn_cancel = QPushButton(tr('cancel'))
        self.btn_cancel.clicked.connect(self.cancel_run)
        hb.addWidget(self.btn_run); hb.addWidget(self.btn_cancel)
        v.addLayout(hb)
        self.btn_run_all = QPushButton(tr('run_all'))
        self.btn_run_all.clicked.connect(lambda: self.run_stack(all_tabs=True))
        v.addWidget(self.btn_run_all)
        self.prog = QProgressBar()
        self.prog.setTextVisible(True)
        self.prog.setFormat('%p%')
        self.prog.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.prog)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(140)
        v.addWidget(self.log)
        self._dock(tr('stack_dock'), w, Qt.DockWidgetArea.RightDockWidgetArea)

    def _build_right(self):
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox(tr('view'))
        f = QFormLayout(g)
        self.cmb_view = QComboBox()
        self.cmb_view.currentIndexChanged.connect(self._view_changed)
        f.addRow(tr('show'), self.cmb_view)
        self.sl_frame = QSlider(Qt.Orientation.Horizontal)
        self.sl_frame.setMinimum(0)
        self.sl_frame.valueChanged.connect(self._frame_changed)
        self.lbl_frame = QLabel('-')
        f.addRow(tr('src_frame'), self.sl_frame)
        f.addRow('', self.lbl_frame)
        hb = QHBoxLayout()
        b = QPushButton(tr('fit')); b.clicked.connect(self.fit_all); hb.addWidget(b)
        b = QPushButton('100%'); b.clicked.connect(self.zoom_100); hb.addWidget(b)
        f.addRow(hb)
        v.addWidget(g)

        g = QGroupBox(tr('retouch'))
        f = QFormLayout(g)
        self.cb_retouch = QCheckBox(tr('brush_mode'))
        self.cb_retouch.toggled.connect(self._retouch_toggled)
        f.addRow(self.cb_retouch)
        self.cmb_source = QComboBox()
        self.cmb_source.currentIndexChanged.connect(lambda _: self._source_changed())
        f.addRow(tr('source'), self.cmb_source)
        # brush size: slider + number, kept in sync
        self.sl_size = QSlider(Qt.Orientation.Horizontal); self.sl_size.setRange(2, 1000); self.sl_size.setValue(60)
        self.sp_size = QSpinBox(); self.sp_size.setRange(2, 3000); self.sp_size.setValue(60)
        self.sl_size.valueChanged.connect(lambda val: self.sp_size.setValue(val) if self.sp_size.value() != val else None)
        self.sp_size.valueChanged.connect(self._size_changed)
        self.sp_size.setAccelerated(True)
        btn_minus, btn_plus = QToolButton(), QToolButton()
        for b, txt, d in ((btn_minus, '−', -1), (btn_plus, '+', 1)):
            b.setText(txt)
            b.setObjectName('step')
            b.setAutoRepeat(True)
            b.setAutoRepeatDelay(350)
            b.setAutoRepeatInterval(45)
            b.clicked.connect(lambda _=False, d=d: self._step_size(d))
        sz = QWidget(); szl = QHBoxLayout(sz); szl.setContentsMargins(0, 0, 0, 0)
        sz.setLayoutDirection(LTR)
        szl.addWidget(btn_minus); szl.addWidget(self.sl_size, 1); szl.addWidget(btn_plus); szl.addWidget(self.sp_size)
        f.addRow(tr('brush_size'), sz)
        self.sl_hard = QSlider(Qt.Orientation.Horizontal); self.sl_hard.setRange(0, 100); self.sl_hard.setValue(40)
        self.sl_hard.valueChanged.connect(lambda _: self._brush_param_changed())
        f.addRow(tr('hardness'), self.sl_hard)
        self.sl_opac = QSlider(Qt.Orientation.Horizontal); self.sl_opac.setRange(5, 100); self.sl_opac.setValue(100)
        self.sl_opac.valueChanged.connect(lambda _: self._brush_param_changed())
        f.addRow(tr('opacity'), self.sl_opac)
        hb = QHBoxLayout()
        self.btn_undo = QPushButton(tr('undo')); self.btn_undo.clicked.connect(self.undo); hb.addWidget(self.btn_undo)
        self.btn_redo = QPushButton(tr('redo')); self.btn_redo.clicked.connect(self.redo); hb.addWidget(self.btn_redo)
        f.addRow(hb)
        help_ = QLabel(tr('retouch_help'))
        help_.setWordWrap(True)
        help_.setObjectName('hint')
        f.addRow(help_)
        v.addWidget(g)

        g = QGroupBox(tr('export'))
        gv = QVBoxLayout(g)
        self.cb_tiff = QCheckBox(tr('also_tiff'))
        self.cb_depth = QCheckBox(tr('also_depth'))
        gv.addWidget(self.cb_tiff); gv.addWidget(self.cb_depth)
        self.lbl_fmt = QLabel('')
        self.lbl_fmt.setWordWrap(True)
        gv.addWidget(self.lbl_fmt)
        self.btn_export = QPushButton(tr('export_btn'))
        self.btn_export.setObjectName('primary')
        self.btn_export.clicked.connect(self.export)
        gv.addWidget(self.btn_export)
        self.btn_export_all = QPushButton(tr('export_all'))
        self.btn_export_all.clicked.connect(self.export_all)
        gv.addWidget(self.btn_export_all)
        v.addWidget(g)
        v.addStretch(1)
        self._dock(tr('result_dock'), w, Qt.DockWidgetArea.LeftDockWidgetArea)

    def _shortcuts(self):
        for seq, fn in ((QKeySequence.StandardKey.Undo, self.undo),
                        (QKeySequence.StandardKey.Redo, self.redo),
                        ('Ctrl+Shift+Z', self.redo),
                        ('B', lambda: self.cb_retouch.toggle()),
                        ('[', lambda: self.sp_size.setValue(int(self.sp_size.value() / 1.2))),
                        (']', lambda: self.sp_size.setValue(int(self.sp_size.value() * 1.2) + 1)),
                        ('Up', lambda: self.sl_frame.setValue(self.sl_frame.value() + 1)),
                        ('Down', lambda: self.sl_frame.setValue(self.sl_frame.value() - 1)),
                        ('Ctrl+0', self.fit_all), ('Ctrl+1', self.zoom_100),
                        ('Ctrl+E', self.export), ('Ctrl+O', self.add_files)):
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)

    def _update_enabled(self):
        has = self.result is not None
        running = self.worker is not None
        self.btn_run.setEnabled(not running)
        self.btn_cancel.setEnabled(running)
        for wdg in (self.cmb_view, self.sl_frame, self.cb_retouch, self.cmb_source,
                    self.btn_export, self.btn_undo, self.btn_redo, self.btn_export_all):
            wdg.setEnabled(has and not running)
        self.tabbar.setEnabled(not running)
        self.btn_newtab.setEnabled(not running)
        self.btn_run_all.setVisible(len(self.tabs) > 1)
        self.btn_run_all.setEnabled(not running)
        self.btn_export_all.setVisible(sum(t['result'] is not None for t in self.tabs) > 1)
        self.cmb_gap.setEnabled(self.cb_multi.isChecked())

    # ---------------------------------------------------------------- files
    def _list_paths(self):
        return list(self.tabs[self.cur_tab]['paths']) if self.tabs else []

    def add_files(self):
        start = self.qs.value('last_dir', os.path.expanduser('~'))
        paths, _ = QFileDialog.getOpenFileNames(self, tr('pick_images'), str(start), file_filter())
        self._add_paths(paths)

    def _add_paths(self, paths, quiet=False):
        paths = [p for p in paths if os.path.splitext(p)[1].lower() in fs_io.ALL_EXT]
        if not paths:
            return
        if not quiet:
            self.qs.setValue('last_dir', os.path.dirname(paths[0]))
        allp = set(self._list_paths()) | set(paths)
        if self.cb_multi.isChecked():
            self._split_into_tabs(allp)
        else:
            self._set_tab_paths(allp)

    def _set_tab_paths(self, paths):
        t = self.tabs[self.cur_tab]
        t['paths'] = sorted(paths, key=lambda p: os.path.basename(p).lower())
        self._show_files()
        self._refresh_tab_titles()
        self.status.showMessage(tr('n_files', n=len(t['paths'])))

    def _split_into_tabs(self, paths):
        """The current tab keeps the first stack; every other stack gets its own tab."""
        paths = list(paths)
        if not paths:
            self._set_tab_paths([])
            return
        for p in paths:
            if p not in self._times:
                self._times[p] = stacks_mod.capture_time(p)
        groups = stacks_mod.split_stacks(paths, self.cmb_gap.currentData() or 0.0, self._times)
        self._set_tab_paths(groups[0])
        for g in groups[1:]:
            self._add_tab(g, select=False)
        self.status.showMessage(tr('n_stacks', n=len(groups), f=len(paths)))
        self._update_enabled()

    def _multi_toggled(self, on):
        self._save_settings(('multi',))
        self._update_enabled()
        if on and len(self._list_paths()) > 1:
            self._split_into_tabs(self._list_paths())

    def _show_files(self):
        """The file list shows only the files of the current tab."""
        self.files.clear()
        for p in self._list_paths():
            self.files.addItem(os.path.basename(p))
            self.files.item(self.files.count() - 1).setData(Qt.ItemDataRole.UserRole, p)

    def remove_files(self):
        sel = {it.data(Qt.ItemDataRole.UserRole) for it in self.files.selectedItems()}
        if sel:
            self._set_tab_paths([p for p in self._list_paths() if p not in sel])

    def clear_files(self):
        self._set_tab_paths([])

    def _file_clicked(self, item):
        """Before a run: preview the file. After a run: show it / use it as the brush source."""
        p = item.data(Qt.ItemDataRole.UserRole)
        if self.result is not None and p in self.result.source_paths:
            self.cmb_source.setCurrentIndex(0)
            self.sl_frame.setValue(self.result.source_paths.index(p))
            if not self.cb_retouch.isChecked():
                for k in range(self.cmb_view.count()):
                    if (self.cmb_view.itemData(k) or (None,))[0] == 'frame':
                        self.cmb_view.setCurrentIndex(k)
                        break
            return
        self._preview_file(p)

    def _preview_file(self, p):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            a, lin = fs_io.load_image(p, half_size=True)
            disp = fs_io.to_display8(a, lin)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('error'), str(ex))
            return
        QApplication.restoreOverrideCursor()
        if self.cb_retouch.isChecked():
            self.cb_retouch.setChecked(False)
        self._previewing = True
        self.viewL.set_image(disp, fit=True)
        self.viewL.viewport().update()
        self.status.showMessage(tr('previewing', f=os.path.basename(p)))

    def _highlight_file(self, i):
        if self.result is None:
            return
        p = self.result.source_paths[i]
        self.files.blockSignals(True)
        for r in range(self.files.count()):
            it = self.files.item(r)
            it.setSelected(it.data(Qt.ItemDataRole.UserRole) == p)
            if it.isSelected():
                self.files.scrollToItem(it)
        self.files.blockSignals(False)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = []
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if os.path.isdir(p):
                paths += [os.path.join(p, f) for f in os.listdir(p)]
            else:
                paths.append(p)
        self._add_paths(paths)

    # ---------------------------------------------------------------- run
    def _settings(self):
        methods = tuple(m for m, c in self.cb_methods.items() if c.isChecked()) or ('B',)
        return engine.Settings(methods=methods, radius=self.sp_radius.value(),
                               smoothing=self.sp_smooth.value(), align=self.cb_align.isChecked(),
                               reference=self.cmb_ref.currentData(), crop=self.cb_crop.isChecked(),
                               normalize_exposure=self.cb_expo.isChecked(),
                               use_gpu=self.cb_gpu.isChecked(), scale=self.cmb_scale.currentData(),
                               local_align=self.cb_local.isChecked())

    def run_stack(self, all_tabs=False):
        jobs = [t for t in (self.tabs if all_tabs else [self.tabs[self.cur_tab]]) if len(t['paths']) >= 2]
        if not jobs:
            QMessageBox.information(self, 'Focus Stacker', tr('need2_msg'))
            return
        if any(t['dirty'] for t in jobs) and \
                QMessageBox.question(self, 'Focus Stacker', tr('unsaved_run')) != QMessageBox.StandardButton.Yes:
            return
        self.cb_retouch.setChecked(False)
        self._save_tab_view()
        for t in jobs:
            if t['result'] is not None:
                t['result'].cleanup()
            t['result'], t['sessions'], t['dirty'] = None, {}, False
            t['view'], t['disp_cache'] = None, {}
        self.result, self.sessions = self.tabs[self.cur_tab]['result'], self.tabs[self.cur_tab]['sessions']
        self._disp_cache = self.tabs[self.cur_tab]['disp_cache']
        self.log.clear()
        self.live.reset()
        self.stack.setCurrentIndex(1)
        self._run_tabs = jobs
        labels = [self._tab_title(t) if len(jobs) > 1 else '' for t in jobs]
        self.worker = Worker([t['paths'] for t in jobs], self._settings(), labels)
        self.worker.progress.connect(self._on_progress)
        self.worker.preview.connect(self.live.update_preview)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()
        self._refresh_tab_titles()
        self._update_enabled()

    def cancel_run(self):
        if self.worker:
            self.worker.cancel()

    def _on_progress(self, f, msg):
        self.prog.setValue(int(f * 100))
        self.status.showMessage(msg)

    def _on_failed(self, msg):
        self.worker = None
        self._run_tabs = []
        self.stack.setCurrentIndex(0)
        self._refresh_tab_titles()
        self._update_enabled()
        self.prog.setValue(0)
        self.log.appendPlainText(msg)
        if msg != tr('cancelled'):
            QMessageBox.warning(self, tr('error'), msg.split('\n\n')[0])

    def _on_done(self, payload):
        results, errors = payload
        self.worker = None
        self.stack.setCurrentIndex(0)
        for t, r in zip(self._run_tabs, results):
            if r is None:
                continue
            t['result'], t['sessions'], t['dirty'] = r, {}, False
            t['view'], t['disp_cache'] = None, {}
            if len(self._run_tabs) > 1:
                self.log.appendPlainText('— ' + self._tab_title(t))
            for line in r.log:
                self.log.appendPlainText(line)
        for e in errors:
            self.log.appendPlainText(e)
        cur = self.tabs[self.cur_tab]
        target = self.cur_tab if cur in self._run_tabs else self.tabs.index(self._run_tabs[0])
        self._run_tabs = []
        self._refresh_tab_titles()
        self._update_enabled()
        self.prog.setValue(100)
        self.status.showMessage(tr('ready'))
        log = self.log.toPlainText()
        for t in self.tabs:
            if t['result'] is not None and not t.get('log'):
                t['log'] = log
        self.tabs[target]['log'] = log
        if target == self.cur_tab:
            self._tab_changed(target, save=False)
        else:
            self.tabbar.blockSignals(True)
            self.tabbar.setCurrentIndex(target)
            self.tabbar.blockSignals(False)
            self._tab_changed(target, save=False)
        if errors:
            QMessageBox.warning(self, tr('error'), tr('stack_errors'))

    def _load_result(self, fit=False, state=None):
        res = self.result
        n = len(res.frames)
        self.sl_frame.blockSignals(True)
        self.sl_frame.setMaximum(n - 1)
        self.sl_frame.setValue(min(state['frame'], n - 1) if state else n // 2)
        self.sl_frame.blockSignals(False)
        self._frame_changed(self.sl_frame.value(), refresh=False)
        self._fill_result_widgets(res)
        self._update_enabled()
        for combo, key in ((self.cmb_view, 'view'), (self.cmb_source, 'source')):
            k = self._combo_index(combo, state[key]) if state else 0
            combo.blockSignals(True)
            combo.setCurrentIndex(max(k, 0))
            combo.blockSignals(False)
        self.refresh_view(fit=fit)
        if state:
            view = (state['transform'], state['center'])
            self._restore_view(view)
            QTimer.singleShot(0, lambda: self._restore_view(view))
            if state.get('retouch') and self._view_key()[0] == 'result':
                self.cb_retouch.setChecked(True)

    def _fill_result_widgets(self, res):
        n = len(res.frames)
        self.sl_frame.blockSignals(True)
        self.sl_frame.setMaximum(n - 1)
        self.sl_frame.blockSignals(False)
        self.cmb_view.blockSignals(True)
        self.cmb_view.clear()
        for m in sorted(res.results):
            self.cmb_view.addItem(tr('result_x', m=m, name=i18n.method_name(m)), ('result', m))
        self.cmb_view.addItem(tr('depth_map'), ('depth', None))
        self.cmb_view.addItem(tr('source_view'), ('frame', None))
        self.cmb_view.blockSignals(False)
        self.cmb_source.blockSignals(True)
        self.cmb_source.clear()
        self.cmb_source.addItem(tr('src_from_list'), ('frame', None))
        for m in sorted(res.results):
            self.cmb_source.addItem(tr('result_m', m=m), ('result', m))
        self.cmb_source.blockSignals(False)
        self.lbl_fmt.setText(tr('format', f=tr('fmt_' + res.source_kind)))

    def _clear_result(self):
        """Removes all results (used when closing the program)."""
        for t in self.tabs:
            if t['result'] is not None:
                t['result'].cleanup()
            t['result'], t['sessions'], t['dirty'] = None, {}, False
        self.result = None
        self.sessions = {}
        self._disp_cache.clear()

    # ---------------------------------------------------------------- display helpers
    def _view_key(self):
        return self.cmb_view.currentData() or ('none', None)

    def _session(self, m):
        s = self.sessions.get(m)
        if s is None:
            s = RetouchSession(self.result.results[m], self._get_source)
            self.sessions[m] = s
            self._sync_brush()
        return s

    def _get_source(self, key):
        kind, val = key
        if kind == 'frame':
            return self.result.load_frame(val, mmap=True)
        return self.sessions[val].img if val in self.sessions else self.result.results[val]

    def _frame_disp(self, i):
        key = ('frame', i)
        d = self._disp_cache.get(key)
        if d is None:
            d = fs_io.to_display8(np.asarray(self.result.load_frame(i)), self.result.is_linear)
            if len(self._disp_cache) > 4:
                self._disp_cache.clear()
            self._disp_cache[key] = d
        return d

    def _result_disp(self, m):
        return fs_io.to_display8(self._session(m).img, self.result.is_linear)

    def refresh_view(self, *_, fit=False):
        """Left (main) view."""
        if self.result is None:
            return
        self._previewing = False
        kind, val = self._view_key()
        if kind == 'depth':
            disp = fs_io.colorize_depth(self.result.depth, len(self.result.frames))
        elif kind == 'frame':
            disp = self._frame_disp(self.sl_frame.value())
        elif kind == 'result':
            disp = self._result_disp(val)
        else:
            return
        self.viewL.set_image(disp, fit=fit)
        self.cb_retouch.setEnabled(kind == 'result')

    def refresh_source_view(self):
        """Right view (brush source), only in brush mode."""
        if self.result is None or not self.paneR.isVisible():
            return
        kind, val = self.cmb_source.currentData() or ('frame', None)
        if kind == 'frame':
            i = self.sl_frame.value()
            disp = self._frame_disp(i)
        else:
            disp = self._result_disp(val)
        self._syncing = True
        self.viewR.set_image(disp, fit=False)
        self._syncing = False
        self._update_headers()
        self.sync_views(self.viewL)

    def _update_headers(self):
        if self.result is None:
            return
        m = self._view_key()[1]
        if self._view_key()[0] == 'result':
            self.hdrL.setText(f"{tr('left_result')} – {tr('result_m', m=m)}")
        kind, val = self.cmb_source.currentData() or ('frame', None)
        if kind == 'frame':
            i = self.sl_frame.value()
            name = f'#{i + 1}  {os.path.basename(self.result.source_paths[i])}'
        else:
            name = tr('result_m', m=val)
        self.hdrR.setText(tr('right_source', s=name))

    def _view_changed(self, *_):
        if self._view_key()[0] != 'result' and self.cb_retouch.isChecked():
            self.cb_retouch.setChecked(False)
        self.refresh_view()

    def _frame_changed(self, i, refresh=True):
        if self.result is None:
            return
        self.lbl_frame.setText(f'{i + 1} / {len(self.result.frames)}  –  {os.path.basename(self.result.source_paths[i])}')
        self._highlight_file(i)
        if refresh:
            if self._view_key()[0] == 'frame':
                self.refresh_view()
            self.refresh_source_view()

    def _source_changed(self):
        self.refresh_source_view()

    # ---------------------------------------------------------------- zoom / scroll sync
    def _other(self, v):
        return self.viewR if v is self.viewL else self.viewL

    def sync_views(self, src):
        dst = self._other(src)
        if self._syncing or not dst.isVisible() or not src.isVisible():
            return
        self._syncing = True
        dst.setTransform(src.transform())
        dst.centerOn(src.center_scene())
        self._syncing = False

    def _restore_view(self, state):
        """Put the main view back at a saved zoom and centre, then mirror it."""
        t, c = state
        self._syncing = True
        self.viewL.setTransform(t)
        self.viewL.centerOn(c)
        self._syncing = False
        self.sync_views(self.viewL)

    def fit_all(self):
        self.viewL.fit()
        self.sync_views(self.viewL)

    def zoom_100(self):
        self.viewL.resetTransform()
        self.sync_views(self.viewL)

    # ---------------------------------------------------------------- cursor
    def mouse_at(self, view, sp):
        if self.result is None or (self._previewing and not self.retouch_active()):
            return
        x, y = sp.x(), sp.y()
        r = self.brush_radius()
        ring = self.retouch_active()
        h, w = self.result.depth.shape
        xi, yi = int(x), int(y)
        text = ''
        if 0 <= xi < w and 0 <= yi < h and not self._previewing and self._view_key()[0] in ('result', 'depth'):
            f = int(round(float(self.result.depth[yi, xi]))) + 1
            text = f'#{f}'
            self.status.showMessage(tr('pixel_info', x=xi, y=yi, f=f))
        self.viewL.set_cursor_overlay((x, y, r, ring, text))
        if self.viewR.isVisible():
            self.viewR.set_cursor_overlay((x, y, r, ring, ''))

    def mouse_left(self):
        for v in (self.viewL, self.viewR):
            v.set_cursor_overlay(None)

    def pick_frame_at(self, x, y):
        if self.result is None:
            return
        h, w = self.result.depth.shape
        xi, yi = int(x), int(y)
        if 0 <= xi < w and 0 <= yi < h:
            self.cmb_source.setCurrentIndex(0)
            self.sl_frame.setValue(int(round(float(self.result.depth[yi, xi]))))

    # ---------------------------------------------------------------- retouch
    def retouch_active(self):
        return self.cb_retouch.isChecked() and self._view_key()[0] == 'result'

    def brush_radius(self):
        return self.sp_size.value() / 2

    def _step_size(self, d):
        """Each step changes the size by ~8%, so holding the button speeds up."""
        v = self.sp_size.value()
        nv = max(v + 1, round(v * 1.08)) if d > 0 else min(v - 1, round(v / 1.08))
        self.sp_size.setValue(int(nv))

    def _brush_param_changed(self):
        self._sync_brush()
        self._save_settings(('hardness', 'opacity'))

    def _size_changed(self, val):
        if self.sl_size.value() != min(val, 1000):
            self.sl_size.blockSignals(True)
            self.sl_size.setValue(min(val, 1000))
            self.sl_size.blockSignals(False)
        self._sync_brush()
        self._save_settings(('brush_size',))

    def _retouch_toggled(self, on):
        state = (self.viewL.transform(), self.viewL.center_scene())
        if on and self.result is not None and self._view_key()[0] != 'result':
            self.cmb_view.setCurrentIndex(0)
        on = on and self.result is not None
        for v in (self.viewL, self.viewR):
            v.setDragMode(QGraphicsView.DragMode.NoDrag if on else QGraphicsView.DragMode.ScrollHandDrag)
        self.paneR.setVisible(on)
        self.hdrL.setVisible(on)
        if on:
            self._center_split()
            self.refresh_source_view()
        self.mouse_left()
        # the panes are resized on the next event-loop pass; centre and restore zoom after it
        self._restore_view(state)

        def later():
            if on:
                self._center_split()
            self._restore_view(state)
        QTimer.singleShot(0, later)

    def _center_split(self):
        total = self.split.width() - self.split.handleWidth()
        self.split.setSizes([total // 2, total - total // 2])

    def _sync_brush(self):
        for s in self.sessions.values():
            s.radius = max(int(self.brush_radius()), 1)
            s.hardness = self.sl_hard.value() / 100
            s.opacity = self.sl_opac.value() / 100

    def _source_key(self, target):
        kind, val = self.cmb_source.currentData()
        if kind == 'frame':
            return ('frame', self.sl_frame.value())
        if val == target:
            return None
        return ('result', val)

    def stroke_begin(self, x, y):
        m = self._view_key()[1]
        s = self._session(m)
        key = self._source_key(m)
        if key is None:
            self.status.showMessage(tr('same_src'))
            return
        self._sync_brush()
        s.source_key = key
        self._apply_rect(s, s.begin_stroke(x, y))

    def stroke_move(self, x, y):
        s = self.sessions.get(self._view_key()[1])
        if s is not None and s._stroke is not None:
            self._apply_rect(s, s.stroke_to(x, y))

    def stroke_end(self):
        s = self.sessions.get(self._view_key()[1])
        if s is not None and s._stroke is not None:
            s.end_stroke()
            self._dirty = True

    def _apply_rect(self, s, rect):
        if rect is None:
            return
        x0, y0, x1, y1 = rect
        patch = fs_io.to_display8(s.img[y0:y1, x0:x1], self.result.is_linear)
        self.viewL.item.update_region(x0, y0, x1, y1, patch)

    def undo(self):
        if self.result is not None and self._view_key()[0] == 'result':
            s = self._session(self._view_key()[1])
            self._apply_rect(s, s.undo())

    def redo(self):
        if self.result is not None and self._view_key()[0] == 'result':
            s = self._session(self._view_key()[1])
            self._apply_rect(s, s.redo())

    # ---------------------------------------------------------------- export
    def export(self):
        if self.result is None:
            return
        kind, val = self._view_key()
        if kind != 'result':
            QMessageBox.information(self, tr('export'), tr('choose_result'))
            return
        r = self.result
        ext = {'raw': '.dng', 'jpeg': '.jpg', 'tiff': '.tif', 'png': '.png'}[r.source_kind]
        start = os.path.join(str(self.qs.value('export_dir', os.path.dirname(r.source_paths[0]))),
                             self._export_name(r, val) + ext)
        path, _ = QFileDialog.getSaveFileName(self, tr('export'), start, f'*{ext}')
        if not path:
            return
        self.qs.setValue('export_dir', os.path.dirname(path))
        out_base = os.path.splitext(path)[0]
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            written = fs_io.export_result(self._session(val).img, r.is_linear, r.source_kind,
                                          out_base, r.reference_path, also_tiff=self.cb_tiff.isChecked())
            if self.cb_depth.isChecked():
                fs_io.write_depth_map(out_base + '_depth.png', r.depth, len(r.frames))
                written.append(out_base + '_depth.png')
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('export_error'), str(ex))
            return
        QApplication.restoreOverrideCursor()
        self._dirty = False
        self.log.appendPlainText(tr('saved') + '\n' + '\n'.join(written))
        self.status.showMessage(tr('saved') + ' ' + os.path.basename(written[0]))

    @staticmethod
    def _export_name(res, m):
        """e.g. DSC00001-DSC00019_19img_D"""
        name = lambda p: os.path.splitext(os.path.basename(p))[0]
        sp = res.source_paths
        return f'{name(sp[0])}-{name(sp[-1])}_{len(sp)}img_{m}'

    def export_all(self):
        done_tabs = [t for t in self.tabs if t['result'] is not None]
        if not done_tabs:
            return
        folder = QFileDialog.getExistingDirectory(self, tr('export_all_title'),
                                                  str(self.qs.value('export_dir', os.path.expanduser('~'))))
        if not folder:
            return
        self.qs.setValue('export_dir', folder)
        want = self._view_key()[1] if self._view_key()[0] == 'result' else 'C'
        written = []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for stk in done_tabs:
                r = stk['result']
                m = want if want in r.results else sorted(r.results)[0]
                img = stk['sessions'][m].img if m in stk['sessions'] else r.results[m]
                base = os.path.join(folder, self._export_name(r, m))
                written += fs_io.export_result(img, r.is_linear, r.source_kind, base, r.reference_path,
                                               also_tiff=self.cb_tiff.isChecked())
                if self.cb_depth.isChecked():
                    fs_io.write_depth_map(base + '_depth.png', r.depth, len(r.frames))
                    written.append(base + '_depth.png')
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('export_error'), str(ex))
            return
        QApplication.restoreOverrideCursor()
        for t in done_tabs:
            t['dirty'] = False
        self.log.appendPlainText(tr('saved') + '\n' + '\n'.join(written))
        self.status.showMessage(tr('saved') + ' ' + str(len(written)))

    def closeEvent(self, e):
        if any(t['dirty'] for t in self.tabs) and QMessageBox.question(self, 'Focus Stacker', tr('unsaved_exit')) != QMessageBox.StandardButton.Yes:
            e.ignore()
            return
        if self.worker:
            self.worker.cancel()
            self.worker.wait(5000)
        self._save_settings()
        self._clear_result()
        e.accept()


def main():
    if sys.platform == 'win32':
        try:   # own taskbar icon instead of Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('FocusStacker.App')
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource('icon.ico')))
    qs = QSettings('FocusStacker', 'FocusStacker')
    i18n.set_lang(str(qs.value('lang', 'en')))
    app.setLayoutDirection(RTL if i18n.LANG == 'he' else LTR)
    theme.apply(app)
    w = MainWindow(qs)
    for p in sys.argv[1:]:
        if os.path.isdir(p):
            w._add_paths([os.path.join(p, f) for f in os.listdir(p)])
        else:
            w._add_paths([p])
    w.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
