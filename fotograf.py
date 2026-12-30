"""Fotoğraf Kolajı Oluşturucu (Tek Dosya - 2026 Modern UI).
Çalıştırmak için: py fotograf.py
Kurulum: py -m pip install customtkinter pillow
İsteğe bağlı: py -m pip install tkinterdnd2 pillow-heif
"""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import tkinter as tk
from dataclasses import asdict, dataclass, field, replace
from math import ceil, hypot, sqrt
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox

import customtkinter as ctk
from PIL import (Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont,
                 ImageOps, ImageTk)

try:  # iPhone HEIC fotoğrafları
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC = True
except ImportError:
    HEIC = False

try:  # Sürükle-bırak
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    TkinterDnD = DND_FILES = None

SETTINGS_FILE = Path.home() / ".kolaj_ayarlar.json"
LOG_FILE = Path.home() / "kolaj_hata.log"
log = logging.getLogger("kolaj")

# ====================== Filtreler ve Ayarlar ======================
FILTERS = {
    "Orijinal": {},
    "Canlı": dict(contrast=12, saturation=25, vibrance=15),
    "Canlı Sıcak": dict(contrast=12, saturation=22, vibrance=15, warmth=35),
    "Canlı Soğuk": dict(contrast=12, saturation=22, vibrance=15, warmth=-35),
    "Dramatik": dict(contrast=30, highlights=-30, shadows=-10, saturation=-12),
    "Dramatik Sıcak": dict(contrast=30, highlights=-30, shadows=-10, saturation=-12, warmth=35),
    "Dramatik Soğuk": dict(contrast=30, highlights=-30, shadows=-10, saturation=-12, warmth=-35),
    "Mono": dict(saturation=-100),
    "Gümüş Ton": dict(saturation=-100, brightness=15, contrast=15, black_point=-10),
    "Noir": dict(saturation=-100, contrast=45, black_point=25, brightness=-10),
}
ADJUSTMENTS = [
    ("auto", "Otomatik", 0), ("exposure", "Pozlama", -100),
    ("brilliance", "Işıltı", -100), ("highlights", "Açık tonlar", -100),
    ("shadows", "Gölgeler", -100), ("contrast", "Kontrast", -100),
    ("brightness", "Parlaklık", -100), ("black_point", "Siyah noktası", -100),
    ("saturation", "Doygunluk", -100), ("vibrance", "Canlılık", -100),
    ("warmth", "Sıcaklık", -100), ("tint", "Renk tonu", -100),
    ("sharpness", "Keskinlik", 0), ("definition", "Netlik", 0),
    ("noise", "Gürültü azaltma", 0), ("vignette", "Vinyet", -100),
]

LAYOUT_PRESETS = {
    "2x2": [(0, 0, .5, .5), (.5, 0, .5, .5), (0, .5, .5, .5), (.5, .5, .5, .5)],
    "3x3": [(c / 3, r / 3, 1 / 3, 1 / 3) for r in range(3) for c in range(3)],
    "1 büyük + 3 küçük": [(0, 0, 2 / 3, 1)] + [(2 / 3, i / 3, 1 / 3, 1 / 3) for i in range(3)],
    "1 üst + 2 alt": [(0, 0, 1, .6), (0, .6, .5, .4), (.5, .6, .5, .4)],
    "1 üst + 3 alt": [(0, 0, 1, 2 / 3)] + [(i / 3, 2 / 3, 1 / 3, 1 / 3) for i in range(3)],
    "1 sol + 2 sağ": [(0, 0, .6, 1), (.6, 0, .4, .5), (.6, .5, .4, .5)],
    "Sandviç": [(0, 0, 1, .25), (0, .25, .5, .5), (.5, .25, .5, .5), (0, .75, 1, .25)],
    "Mozaik": [(0, 0, .6, .6), (.6, 0, .4, .35), (.6, .35, .4, .65),
               (0, .6, .3, .4), (.3, .6, .3, .4)],
    "Ortada büyük": [(0, 0, .25, .5), (0, .5, .25, .5), (.25, 0, .5, 1),
                     (.75, 0, .25, .5), (.75, .5, .25, .5)],
}
LAYOUTS = ["Otomatik", *LAYOUT_PRESETS, "Yatay şerit", "Dikey şerit"]
FONTS = {
    "Arial": "arial.ttf", "Arial Kalın": "arialbd.ttf", "Times": "times.ttf",
    "Georgia": "georgia.ttf", "Verdana": "verdana.ttf", "Impact": "impact.ttf",
    "Comic Sans": "comic.ttf", "El yazısı": "segoesc.ttf", "Daktilo": "consola.ttf",
}
SIZES = {
    "Kare": (2048, 2048),
    "Oran 9:16": (1440, 2560), "Oran 8:10": (1638, 2048), "Oran 5:7": (1500, 2100),
    "Oran 3:4": (1536, 2048), "Oran 3:5": (1500, 2500), "Oran 2:3": (1600, 2400),
    "iPhone 18 Pro Max": (1320, 2868), "iPhone 18 Pro / 17": (1206, 2622),
    "iPhone Air": (1260, 2736), "iPhone 16 Plus / 15 Pro Max": (1290, 2796),
    "iPhone 16 / 15": (1179, 2556), "iPhone 14 / 13 / 16e": (1170, 2532),
    "Instagram gönderi": (1080, 1350), "Instagram hikâye": (1080, 1920),
}
PATTERNS = "*.jpg *.jpeg *.png *.bmp *.webp *.gif *.tif *.tiff *.heic *.heif"
FILETYPES = [("Fotoğraflar", PATTERNS), ("Tüm dosyalar", "*.*")]
REMEMBER = ("layout", "width", "height", "margin", "spacing", "background",
            "radius", "border", "border_color")

# Modern tema renkleri
BG = "#0c0d10"
SURFACE = "#15171c"
CARD = "#1e2128"
BORDER = "#2d313b"
TEXT = "#f5f6f8"
MUTED = "#9aa0ab"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
DANGER = "#ef4444"


@dataclass
class Photo:
    path: str
    zoom: float = 1.0
    cx: float = 0.5
    cy: float = 0.5
    rotation: int = 0
    flip: bool = False
    filter: str = "Orijinal"
    strength: int = 100
    adjust: dict = field(default_factory=dict)


@dataclass
class Settings:
    layout: str = "Otomatik"
    width: int = 2048
    height: int = 2048
    margin: int = 40
    spacing: int = 20
    background: str = "#ffffff"
    radius: int = 16
    border: int = 0
    border_color: str = "#000000"
    texts: list = field(default_factory=list)


def new_text() -> dict:
    return dict(
        text="Yazı", size=120, color="#222222", font="Arial",
        shadow=True, x=0.5, y=0.92,
        stroke_width=0, stroke_color="#000000",
        box_alpha=0, box_color="#000000", box_radius=18,
    )


def _hex_to_rgba(hex_color: str, alpha: int) -> tuple[int, int, int, int]:
    c = (hex_color or "#000000").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except ValueError:
        r, g, b = 0, 0, 0
    return r, g, b, max(0, min(255, int(alpha)))


def unit(s: Settings) -> float:
    return max(s.width, s.height) / 2048


def adjust_image(image: Image.Image, values: dict) -> Image.Image:
    v = {key: values.get(key, 0) / 100 for key, _, _ in ADJUSTMENTS}
    long_side = max(image.size)
    if v["noise"]:
        image = Image.blend(image, image.filter(ImageFilter.MedianFilter(3)), v["noise"])
    if v["auto"]:
        auto = ImageOps.autocontrast(image, cutoff=0.5, preserve_tone=True)
        image = Image.blend(image, auto, v["auto"])

    shadows = v["shadows"] + 0.6 * v["brilliance"]
    highlights = v["highlights"] - 0.4 * v["brilliance"]
    contrast = v["contrast"] + 0.15 * v["brilliance"]
    black = 0.2 * v["black_point"]
    lut = []
    for i in range(256):
        x = min(i / 255 * 2 ** v["exposure"], 1.0)
        x = x ** (2 ** -v["brightness"])
        x += 0.9 * max(-1, min(shadows, 1)) * x * (1 - x) ** 3
        x += 0.9 * max(-1, min(highlights, 1)) * x ** 3 * (1 - x)
        x = (x - 0.5) * (1 + 0.8 * contrast) + 0.5
        x = (x - black) / (1 - black) if black > 0 else x * (1 + black) - black
        lut.append(min(max(x, 0.0), 1.0))
    gains = (1 + 0.15 * v["warmth"], 1 - 0.12 * v["tint"], 1 - 0.15 * v["warmth"])
    tone = [min(255, round(x * 255)) for x in lut]
    if tone != list(range(256)):
        image = image.point(tone * 3)
    if v["saturation"]:
        image = ImageEnhance.Color(image).enhance(1 + v["saturation"])
    if v["vibrance"]:
        boosted = ImageEnhance.Color(image).enhance(1 + 0.8 * v["vibrance"])
        mask = ImageOps.invert(image.convert("HSV").getchannel("S"))
        image = Image.composite(boosted, image, mask)
    if v["warmth"] or v["tint"]:
        image = image.point([min(255, round(i * g)) for g in gains for i in range(256)])
    if v["definition"]:
        image = image.filter(ImageFilter.UnsharpMask(
            radius=max(1, long_side / 100), percent=round(80 * v["definition"]), threshold=0))
    if v["sharpness"]:
        image = image.filter(ImageFilter.UnsharpMask(
            radius=max(0.6, long_side / 1000), percent=round(200 * v["sharpness"]), threshold=2))
    if v["vignette"]:
        mask = Image.radial_gradient("L").resize(image.size)
        amount = abs(v["vignette"])
        mask = mask.point([round(min(255, max(0, i - 80) * 1.7) * amount) for i in range(256)])
        edge = "black" if v["vignette"] > 0 else "white"
        image = Image.composite(Image.new("RGB", image.size, edge), image, mask)
    return image


def apply_look(image: Image.Image, name: str, strength: int, adjust: dict) -> Image.Image:
    if FILTERS.get(name):
        image = Image.blend(image, adjust_image(image, FILTERS[name]), strength / 100)
    if any(adjust.values()):
        image = adjust_image(image, adjust)
    return image


def load_image(path: str, max_side: int | None = None) -> Image.Image:
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source)
            if image.mode in ("RGBA", "LA", "P"):
                image = image.convert("RGBA")
                base = Image.new("RGBA", image.size, "white")
                image = Image.alpha_composite(base, image)
            image = image.convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        hint = " - HEIC için: py -m pip install pillow-heif" if (
            Path(path).suffix.lower() in (".heic", ".heif") and not HEIC) else ""
        raise ValueError(f"Fotoğraf açılamadı: {Path(path).name} ({error}){hint}") from error
    if max_side:
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return image


def transform(image: Image.Image, photo: Photo) -> Image.Image:
    turns = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
             270: Image.Transpose.ROTATE_90}
    if photo.rotation in turns:
        image = image.transpose(turns[photo.rotation])
    return ImageOps.mirror(image) if photo.flip else image


def layout_cells(layout: str, count: int):
    if layout in LAYOUT_PRESETS:
        return LAYOUT_PRESETS[layout]
    n = max(count, 1)
    if layout == "Yatay şerit":
        return [(i / n, 0, 1 / n, 1) for i in range(n)]
    if layout == "Dikey şerit":
        return [(0, i / n, 1, 1 / n) for i in range(n)]
    cols = ceil(sqrt(n))
    rows = ceil(n / cols)
    cells = []
    for r in range(rows):
        in_row = min(cols, n - r * cols)
        cells += [(c / in_row, r / rows, 1 / in_row, 1 / rows) for c in range(in_row)]
    return cells


def cell_rects(s: Settings, count: int):
    margin, spacing = round(s.margin * unit(s)), round(s.spacing * unit(s))
    inner_w, inner_h = s.width - 2 * margin, s.height - 2 * margin
    rects = []
    for x, y, w, h in layout_cells(s.layout, count):
        left = margin + round(x * (inner_w + spacing))
        top = margin + round(y * (inner_h + spacing))
        right = margin + round((x + w) * (inner_w + spacing)) - spacing
        bottom = margin + round((y + h) * (inner_h + spacing)) - spacing
        rects.append((left, top, max(right, left + 1), max(bottom, top + 1)))
    return rects


def min_zoom(image_size, cell_size) -> float:
    rx, ry = cell_size[0] / image_size[0], cell_size[1] / image_size[1]
    return min(rx, ry) / max(rx, ry)


def photo_scale(photo: Photo, image_size, cell_size) -> float:
    fill = max(cell_size[0] / image_size[0], cell_size[1] / image_size[1])
    return fill * max(photo.zoom, min_zoom(image_size, cell_size))


def crop_box(photo: Photo, image_size, cell_size):
    iw, ih = image_size
    cw, ch = cell_size
    scale = photo_scale(photo, image_size, cell_size)
    w, h = min(cw / scale, iw), min(ch / scale, ih)
    left = min(max(photo.cx * iw - w / 2, 0), iw - w)
    top = min(max(photo.cy * ih - h / 2, 0), ih - h)
    return left, top, left + w, top + h


def load_font(name: str, size: int):
    for file in (FONTS.get(name, "arial.ttf"), "arial.ttf", "DejaVuSans.ttf",
                 "/System/Library/Fonts/Supplemental/Arial.ttf"):
        try:
            return ImageFont.truetype(file, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def text_layout(s: Settings, item: dict):
    font = load_font(item["font"], max(1, round(item["size"] * unit(s))))
    return (item["x"] * s.width, item["y"] * s.height), font


def text_box(s: Settings, item: dict):
    point, font = text_layout(s, item)
    box = ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox(
        point, item["text"] or " ", font=font, anchor="mm"
    )
    pad = max(6, round(10 * unit(s)))
    return box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad


def render(photos, s: Settings, loader=load_image, draw_texts: bool = True) -> Image.Image:
    canvas = Image.new("RGB", (s.width, s.height), s.background)
    for index, (left, top, right, bottom) in enumerate(cell_rects(s, len(photos))):
        size = (right - left, bottom - top)
        if index < len(photos):
            photo = photos[index]
            image = transform(loader(photo.path), photo)
            box = crop_box(photo, image.size, size)
            scale = photo_scale(photo, image.size, size)
            part_size = (max(1, min(size[0], round((box[2] - box[0]) * scale))),
                         max(1, min(size[1], round((box[3] - box[1]) * scale))))
            part = image.resize(part_size, Image.Resampling.LANCZOS, box=box)
            part = apply_look(part, photo.filter, photo.strength, photo.adjust)
            tile = Image.new("RGB", size, s.background)
            tile.paste(part, ((size[0] - part_size[0]) // 2, (size[1] - part_size[1]) // 2))
        else:
            tile = Image.new("RGB", size, "#d9d9d9")
        radius = min(round(s.radius * unit(s)), min(size) // 2)
        border = round(s.border * unit(s))
        shape = (0, 0, size[0] - 1, size[1] - 1)
        mask = Image.new("L", size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(shape, radius, fill=255)
        if border:
            ImageDraw.Draw(tile).rounded_rectangle(shape, radius, outline=s.border_color,
                                                   width=border)
        canvas.paste(tile, (left, top), mask)

    if draw_texts and s.texts:
        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        u = unit(s)
        for item in s.texts:
            content = item.get("text", "")
            if not content:
                continue
            point, font = text_layout(s, item)
            box_alpha = int(item.get("box_alpha", 0))
            if box_alpha > 0:
                bbox = odraw.textbbox(point, content, font=font, anchor="mm")
                pad_x = max(10, round(24 * u))
                pad_y = max(6, round(14 * u))
                rect = (bbox[0] - pad_x, bbox[1] - pad_y, bbox[2] + pad_x, bbox[3] + pad_y)
                rad = max(4, round(int(item.get("box_radius", 18)) * u))
                odraw.rounded_rectangle(
                    rect, radius=rad,
                    fill=_hex_to_rgba(item.get("box_color", "#000000"), box_alpha),
                )
            if item.get("shadow"):
                offset = max(1, round(item["size"] * u / 20))
                odraw.text((point[0] + offset, point[1] + offset), content, font=font,
                           fill=(0, 0, 0, 180), anchor="mm")
            stroke_w = max(0, round(int(item.get("stroke_width", 0)) * u))
            stroke_fill = _hex_to_rgba(item.get("stroke_color", "#000000"), 255) if stroke_w else None
            odraw.text(
                point, content, font=font,
                fill=_hex_to_rgba(item["color"], 255),
                anchor="mm",
                stroke_width=stroke_w,
                stroke_fill=stroke_fill,
            )
        canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    return canvas


def save_image(image: Image.Image, path: str) -> None:
    if Path(path).suffix.lower() in (".jpg", ".jpeg"):
        image.save(path, quality=95, subsampling=0)
    else:
        image.save(path)


# ====================== Modern Arayüz ======================
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class CollageApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Kolaj Studio")
        self.geometry("1380x840")
        self.minsize(1120, 720)
        self.configure(fg_color=BG)

        self.photos: list[Photo] = []
        self.thumbs: dict[str, Image.Image] = {}
        self.settings = Settings()
        self.preview_settings: Settings | None = None
        self.folder = str(Path.home())
        self.selected_idx: int | None = None
        self.text_index: int | None = None
        self.project_path: str | None = None

        self.results: queue.Queue = queue.Queue()
        self.generation = 0
        self.pending = None
        self.factor = 1.0
        self.origin = (0, 0)
        self.drag = None
        self.drag_id = 0
        self.text_drag_checkpointed = False
        self.swap_target: int | None = None
        self.press_canvas_xy: tuple[int, int] | None = None
        self.swap_threshold = 18
        self.snap_threshold = 0.025
        self.snap_guides: set[str] = set()
        self.tk_image = None
        self.restoring = False
        self.undo_stack: list[str] = []
        self.redo_stack: list[str] = []
        self.thumb_refs = []
        self.layout_icons = []

        self._load_preferences()
        self._build_ui()
        self._sync_all()
        self.saved_state = self._snapshot()
        self.report_callback_exception = self._crash
        self.after(50, self._poll)
        self._refresh()

    def _snapshot(self) -> str:
        return json.dumps({
            "photos": [asdict(p) for p in self.photos],
            "settings": asdict(self.settings),
        }, ensure_ascii=False)

    def _checkpoint(self):
        snap = self._snapshot()
        if not self.undo_stack or self.undo_stack[-1] != snap:
            self.undo_stack.append(snap)
            if len(self.undo_stack) > 40:
                self.undo_stack.pop(0)
            self.redo_stack.clear()

    def _restore(self, snap: str):
        data = json.loads(snap)
        self.photos = [Photo(**item) for item in data["photos"]]
        self.settings = Settings(**data["settings"])
        if self.selected_idx is not None and self.selected_idx >= len(self.photos):
            self.selected_idx = len(self.photos) - 1 if self.photos else None
        if self.text_index is not None and self.text_index >= len(self.settings.texts):
            self.text_index = len(self.settings.texts) - 1 if self.settings.texts else None
        self._rebuild_photo_list()
        self._sync_all()
        self._refresh()

    def _undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())

    def _redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())

    def _build_ui(self):
        topbar = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, height=58)
        topbar.pack(side="top", fill="x")
        topbar.pack_propagate(False)

        ctk.CTkLabel(topbar, text="◆ Kolaj Studio",
                     font=ctk.CTkFont(size=17, weight="bold"), text_color=TEXT).pack(
            side="left", padx=(20, 22))

        for label, cmd in (("↶", self._undo), ("↷", self._redo)):
            ctk.CTkButton(topbar, text=label, width=38, height=34, corner_radius=9,
                          fg_color=CARD, hover_color=BORDER, command=cmd).pack(side="left", padx=2)

        for label, cmd in (("⟲ Sola", lambda: self._rotate(-90)),
                           ("⟳ Sağa", lambda: self._rotate(90)),
                           ("⇋ Aynala", self._mirror)):
            ctk.CTkButton(topbar, text=label, width=76, height=34, corner_radius=9,
                          fg_color=CARD, hover_color=BORDER, command=cmd).pack(side="left", padx=2)

        ctk.CTkButton(topbar, text="Aç", width=56, height=34, corner_radius=9,
                      fg_color="transparent", border_width=1, border_color=BORDER,
                      hover_color=CARD, command=self._open_project).pack(side="left", padx=(14, 3))
        ctk.CTkButton(topbar, text="Kaydet", width=72, height=34, corner_radius=9,
                      fg_color="transparent", border_width=1, border_color=BORDER,
                      hover_color=CARD, command=self._save_project).pack(side="left", padx=3)

        self.export_btn = ctk.CTkButton(
            topbar, text="Dışa Aktar", width=128, height=36, corner_radius=10,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=13, weight="bold"), command=self._export
        )
        self.export_btn.pack(side="right", padx=18)

        body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        body.pack(fill="both", expand=True, padx=12, pady=12)

        left = ctk.CTkFrame(body, width=252, fg_color=SURFACE, corner_radius=16,
                            border_width=1, border_color=BORDER)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)

        ctk.CTkLabel(left, text="Fotoğraflar", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TEXT).pack(anchor="w", padx=16, pady=(14, 8))
        ctk.CTkButton(left, text="＋ Fotoğraf Ekle", height=38, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=ctk.CTkFont(weight="bold"),
                      command=self._add_photos).pack(fill="x", padx=14, pady=(0, 10))

        self.photo_scroll = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.photo_scroll.pack(fill="both", expand=True, padx=8, pady=4)

        actions = ctk.CTkFrame(left, fg_color="transparent")
        actions.pack(fill="x", padx=12, pady=12)
        for text, cmd, col in (("↑", lambda: self._move(-1), CARD),
                               ("↓", lambda: self._move(1), CARD),
                               ("Sil", self._remove, "#3b1d22")):
            ctk.CTkButton(actions, text=text, height=32, corner_radius=8,
                          fg_color=col, hover_color=DANGER if text == "Sil" else BORDER,
                          command=cmd).pack(side="left", expand=True, fill="x", padx=2)

        right = ctk.CTkFrame(body, width=326, fg_color=SURFACE, corner_radius=16,
                             border_width=1, border_color=BORDER)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)

        self.tab_var = ctk.StringVar(value="Yerleşim")
        ctk.CTkSegmentedButton(
            right, values=["Yerleşim", "Filtre", "Ayar", "Yazı"],
            variable=self.tab_var, command=self._switch_tab,
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=CARD, unselected_hover_color=BORDER,
            fg_color=BG, height=36, corner_radius=10
        ).pack(fill="x", padx=12, pady=(14, 8))

        self.tab_scroll = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.tab_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.tabs = {
            k: ctk.CTkFrame(self.tab_scroll, fg_color="transparent")
            for k in ("Yerleşim", "Filtre", "Ayar", "Yazı")
        }
        self._build_layout_tab(self.tabs["Yerleşim"])
        self._build_filter_tab(self.tabs["Filtre"])
        self._build_adjust_tab(self.tabs["Ayar"])
        self._build_text_tab(self.tabs["Yazı"])
        self._switch_tab("Yerleşim")

        center = ctk.CTkFrame(body, fg_color=SURFACE, corner_radius=16,
                              border_width=1, border_color=BORDER)
        center.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(center, bg="#08090c", highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        self.canvas.bind("<Configure>", lambda _: self._refresh())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<MouseWheel>", lambda e: self._on_zoom(e, 1 if e.delta > 0 else -1))

        if TkinterDnD and hasattr(self.canvas, "drop_target_register"):
            try:
                for widget in (self.canvas, self.photo_scroll):
                    widget.drop_target_register(DND_FILES)
                    widget.dnd_bind("<<Drop>>", lambda e: self._load_paths(
                        self.tk.splitlist(e.data)))
            except tk.TclError:
                pass

        self.status_var = tk.StringVar(value="Fotoğraf ekleyerek başlayın.")
        ctk.CTkLabel(center, textvariable=self.status_var, text_color=MUTED,
                     font=ctk.CTkFont(size=12)).pack(anchor="w", padx=16, pady=(2, 10))

        self.bind_all("<Control-z>", lambda _: self._undo())
        self.bind_all("<Control-y>", lambda _: self._redo())
        self.bind_all("<Control-s>", lambda _: self._save_project())
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _switch_tab(self, name: str):
        for frame in self.tabs.values():
            frame.pack_forget()
        self.tabs[name].pack(fill="both", expand=True)

    def _slider(self, parent, label: str, low: int, high: int, initial: int, on_change):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(9, 2))
        ctk.CTkLabel(row, text=label, text_color=TEXT,
                     font=ctk.CTkFont(size=12)).pack(side="left")
        val_lbl = ctk.CTkLabel(row, text=str(initial), text_color=ACCENT,
                               font=ctk.CTkFont(size=12, weight="bold"))
        val_lbl.pack(side="right")

        def _cb(v):
            iv = round(float(v))
            val_lbl.configure(text=str(iv))
            if not self.restoring:
                on_change(iv)

        s = ctk.CTkSlider(parent, from_=low, to=high, number_of_steps=max(1, high - low),
                          button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                          progress_color=ACCENT, fg_color=CARD, command=_cb)
        s.set(initial)
        s.pack(fill="x")
        return s, val_lbl

    def _build_layout_tab(self, page):
        ctk.CTkLabel(page, text="Şablon", text_color=MUTED,
                     font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", pady=(2, 6))
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(fill="x")
        self.layout_btns = {}
        for i, name in enumerate(LAYOUTS):
            icon = Image.new("RGB", (40, 40), CARD)
            d = ImageDraw.Draw(icon)
            for x, y, w, h in layout_cells(name, 3 if "şerit" in name else 4):
                d.rounded_rectangle((x * 38 + 2, y * 38 + 2, (x + w) * 38, (y + h) * 38),
                                    radius=3, fill="#71717a")
            img = ctk.CTkImage(light_image=icon, dark_image=icon, size=(34, 34))
            self.layout_icons.append(img)
            btn = ctk.CTkButton(grid, text="", image=img, width=58, height=46, corner_radius=10,
                                fg_color=CARD, hover_color=BORDER, border_width=1,
                                border_color=BORDER, command=lambda n=name: self._set_layout(n))
            btn.grid(row=i // 4, column=i % 4, padx=3, pady=3)
            self.layout_btns[name] = btn

        ctk.CTkLabel(page, text="Boyut", text_color=MUTED,
                     font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", pady=(14, 4))
        self.size_menu = ctk.CTkOptionMenu(
            page, values=list(SIZES.keys()), fg_color=CARD, button_color=CARD,
            button_hover_color=BORDER, dropdown_fg_color=SURFACE, corner_radius=9,
            command=self._set_size
        )
        self.size_menu.pack(fill="x")

        self.landscape_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(page, text="Yatay çevir", variable=self.landscape_var,
                        fg_color=ACCENT, hover_color=ACCENT_HOVER,
                        command=self._apply_orientation).pack(anchor="w", pady=(8, 2))

        self.setting_sliders = {}
        for key, label, high in (("margin", "Kenar boşluğu", 200),
                                 ("spacing", "Fotoğraf arası", 150),
                                 ("radius", "Köşe yuvarlaklığı", 200),
                                 ("border", "Çerçeve kalınlığı", 40)):
            s, _ = self._slider(page, label, 0, high, getattr(self.settings, key),
                                lambda v, k=key: self._update_setting(k, v))
            self.setting_sliders[key] = s

        colors = ctk.CTkFrame(page, fg_color="transparent")
        colors.pack(fill="x", pady=(14, 4))
        ctk.CTkButton(colors, text="Arka Plan", height=34, corner_radius=9,
                      fg_color=CARD, hover_color=BORDER,
                      command=lambda: self._pick_color("background")).pack(
            side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(colors, text="Çerçeve", height=34, corner_radius=9,
                      fg_color=CARD, hover_color=BORDER,
                      command=lambda: self._pick_color("border_color")).pack(
            side="left", expand=True, fill="x", padx=(4, 0))

    def _build_filter_tab(self, page):
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(fill="x", pady=(4, 8))
        grid.grid_columnconfigure((0, 1), weight=1)
        self.filter_btns = {}
        for i, name in enumerate(FILTERS):
            btn = ctk.CTkButton(grid, text=name, height=38, corner_radius=10,
                                fg_color=CARD, hover_color=BORDER, border_width=1,
                                border_color=BORDER, command=lambda n=name: self._set_filter(n))
            btn.grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=3)
            self.filter_btns[name] = btn

        self.strength_slider, _ = self._slider(page, "Filtre yoğunluğu", 0, 100, 100,
                                               self._set_strength)
        ctk.CTkButton(page, text="Tüm Fotoğraflara Uygula", height=36, corner_radius=10,
                      fg_color=CARD, hover_color=ACCENT,
                      command=self._apply_all).pack(fill="x", pady=(16, 4))

    def _build_adjust_tab(self, page):
        self.adjust_sliders = {}
        for key, label, low in ADJUSTMENTS:
            s, lbl = self._slider(page, label, low, 100, 0,
                                  lambda v, k=key: self._set_adjust(k, v))
            self.adjust_sliders[key] = (s, lbl)
        ctk.CTkButton(page, text="Ayarları Sıfırla", height=34, corner_radius=10,
                      fg_color=CARD, hover_color=DANGER,
                      command=self._reset_adjust).pack(fill="x", pady=(14, 4))

    def _build_text_tab(self, page):
        ctk.CTkButton(page, text="＋ Yeni Yazı Ekle", height=36, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=self._add_text).pack(fill="x", pady=(2, 8))

        self.text_entry = ctk.CTkEntry(page, placeholder_text="Yazı içeriği...",
                                       fg_color=CARD, border_color=BORDER)
        self.text_entry.pack(fill="x", pady=(0, 8))
        self.text_entry.bind("<KeyRelease>", lambda _: self._edit_text_content())

        self.font_menu = ctk.CTkOptionMenu(
            page, values=list(FONTS.keys()), fg_color=CARD, button_color=CARD,
            dropdown_fg_color=SURFACE, command=lambda v: self._edit_text("font", v)
        )
        self.font_menu.pack(fill="x")

        self.text_size_slider, _ = self._slider(page, "Yazı boyutu", 24, 320, 120,
                                                lambda v: self._edit_text("size", v))
        self.stroke_slider, _ = self._slider(page, "Kontur kalınlığı", 0, 20, 0,
                                             lambda v: self._edit_text("stroke_width", v))
        self.box_alpha_slider, _ = self._slider(page, "Kutu opaklığı", 0, 255, 0,
                                                lambda v: self._edit_text("box_alpha", v))
        self.box_radius_slider, _ = self._slider(page, "Kutu köşesi", 0, 64, 18,
                                                 lambda v: self._edit_text("box_radius", v))

        self.shadow_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(page, text="Gölge ekle", variable=self.shadow_var,
                        fg_color=ACCENT,
                        command=lambda: self._edit_text("shadow", self.shadow_var.get())).pack(
            anchor="w", pady=(10, 4))

        btns = ctk.CTkFrame(page, fg_color="transparent")
        btns.pack(fill="x", pady=(8, 0))
        ctk.CTkButton(btns, text="Yazı", height=32, corner_radius=9, fg_color=CARD,
                      command=self._pick_text_color).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(btns, text="Kontur", height=32, corner_radius=9, fg_color=CARD,
                      command=lambda: self._pick_text_subcolor("stroke_color")).pack(
            side="left", expand=True, fill="x", padx=3)
        ctk.CTkButton(btns, text="Kutu", height=32, corner_radius=9, fg_color=CARD,
                      command=lambda: self._pick_text_subcolor("box_color")).pack(
            side="left", expand=True, fill="x", padx=(3, 0))

        ctk.CTkButton(page, text="Yazıyı Sil", height=34, corner_radius=9, fg_color="#3b1d22",
                      hover_color=DANGER, command=self._delete_text).pack(fill="x", pady=(8, 0))

    # ---------- Senkronizasyon ----------
    def _sync_all(self):
        self.restoring = True
        s = self.settings
        for key, slider in self.setting_sliders.items():
            slider.set(getattr(s, key))
        for k, b in self.layout_btns.items():
            b.configure(border_color=ACCENT if k == s.layout else BORDER)
        self.restoring = False
        self._sync_photo_controls()
        self._sync_text_controls()

    def _current(self) -> Photo | None:
        if self.selected_idx is not None and 0 <= self.selected_idx < len(self.photos):
            return self.photos[self.selected_idx]
        return None

    def _sync_photo_controls(self):
        p = self._current()
        self.restoring = True
        for key, (slider, lbl) in self.adjust_sliders.items():
            val = p.adjust.get(key, 0) if p else 0
            slider.set(val)
            lbl.configure(text=str(val))
        self.strength_slider.set(p.strength if p else 100)
        for name, btn in self.filter_btns.items():
            btn.configure(border_color=ACCENT if (p and p.filter == name) else BORDER)
        self.restoring = False

    def _sync_text_controls(self):
        self.restoring = True
        if self.text_index is not None and 0 <= self.text_index < len(self.settings.texts):
            item = self.settings.texts[self.text_index]
            self.text_entry.delete(0, "end")
            self.text_entry.insert(0, item["text"])
            self.font_menu.set(item["font"])
            self.text_size_slider.set(item["size"])
            self.stroke_slider.set(int(item.get("stroke_width", 0)))
            self.box_alpha_slider.set(int(item.get("box_alpha", 0)))
            self.box_radius_slider.set(int(item.get("box_radius", 18)))
            self.shadow_var.set(bool(item.get("shadow", False)))
        else:
            self.text_entry.delete(0, "end")
        self.restoring = False

    def _rebuild_photo_list(self):
        for w in self.photo_scroll.winfo_children():
            w.destroy()
        self.thumb_refs.clear()
        for i, p in enumerate(self.photos):
            active = i == self.selected_idx
            img = self.thumbs.get(p.path)
            cimg = None
            if img:
                t = transform(img.copy(), p)
                t.thumbnail((42, 42))
                cimg = ctk.CTkImage(light_image=t, dark_image=t, size=(42, 42))
                self.thumb_refs.append(cimg)
            name = Path(p.path).name
            if len(name) > 18:
                name = name[:16] + "…"
            ctk.CTkButton(
                self.photo_scroll, text=f" {i + 1}. {name}", image=cimg,
                anchor="w", height=52, corner_radius=10,
                fg_color=ACCENT if active else CARD,
                hover_color=ACCENT_HOVER if active else BORDER,
                command=lambda idx=i: self._select(idx)
            ).pack(fill="x", pady=3)

    def _select(self, idx: int):
        self.selected_idx = idx
        self._rebuild_photo_list()
        self._sync_photo_controls()
        self._draw_overlay()

    # ---------- Aksiyonlar ----------
    def _add_photos(self):
        paths = filedialog.askopenfilenames(filetypes=FILETYPES, initialdir=self.folder)
        if paths:
            self._load_paths(paths)

    def _load_paths(self, paths):
        self.folder = str(Path(paths[0]).parent)
        self.status_var.set("Fotoğraflar yükleniyor...")

        def work():
            loaded, errors = [], []
            for path in paths:
                try:
                    loaded.append((path, load_image(path, 1400)))
                except ValueError as err:
                    errors.append(str(err))
            self.results.put(("loaded", loaded, errors))

        threading.Thread(target=work, daemon=True).start()

    def _move(self, step: int):
        i = self.selected_idx
        if i is None or not 0 <= i + step < len(self.photos):
            return
        self._checkpoint()
        self.photos[i], self.photos[i + step] = self.photos[i + step], self.photos[i]
        self._select(i + step)
        self._refresh()

    def _remove(self):
        i = self.selected_idx
        if i is None or i >= len(self.photos):
            return
        self._checkpoint()
        del self.photos[i]
        self.selected_idx = min(i, len(self.photos) - 1) if self.photos else None
        self._rebuild_photo_list()
        self._sync_photo_controls()
        self._refresh()

    def _rotate(self, deg: int):
        p = self._current()
        if p:
            self._checkpoint()
            p.rotation = (p.rotation + deg) % 360
            p.cx = p.cy = 0.5
            self._rebuild_photo_list()
            self._refresh()

    def _mirror(self):
        p = self._current()
        if p:
            self._checkpoint()
            p.flip = not p.flip
            p.cx = 1 - p.cx
            self._rebuild_photo_list()
            self._refresh()

    def _set_layout(self, name: str):
        self._checkpoint()
        self.settings = replace(self.settings, layout=name)
        for k, b in self.layout_btns.items():
            b.configure(border_color=ACCENT if k == name else BORDER)
        self._refresh()

    def _set_size(self, name: str):
        self._checkpoint()
        w, h = SIZES[name]
        if self.landscape_var.get():
            w, h = h, w
        self.settings = replace(self.settings, width=w, height=h)
        self._refresh()

    def _apply_orientation(self):
        self._checkpoint()
        w, h = self.settings.height, self.settings.width
        self.settings = replace(self.settings, width=w, height=h)
        self._refresh()

    def _update_setting(self, key: str, value: int):
        self._checkpoint()
        self.settings = replace(self.settings, **{key: value})
        self._refresh()

    def _pick_color(self, key: str):
        c = colorchooser.askcolor(getattr(self.settings, key))[1]
        if c:
            self._checkpoint()
            self.settings = replace(self.settings, **{key: c})
            self._refresh()

    def _set_filter(self, name: str):
        p = self._current()
        if p:
            self._checkpoint()
            p.filter, p.strength = name, 100
            self._sync_photo_controls()
            self._refresh()

    def _set_strength(self, val: int):
        p = self._current()
        if p:
            self._checkpoint()
            p.strength = val
            self._refresh()

    def _set_adjust(self, key: str, val: int):
        p = self._current()
        if p:
            self._checkpoint()
            p.adjust = {**p.adjust, key: val}
            self._refresh()

    def _reset_adjust(self):
        p = self._current()
        if p:
            self._checkpoint()
            p.adjust, p.filter, p.strength = {}, "Orijinal", 100
            self._sync_photo_controls()
            self._refresh()

    def _apply_all(self):
        p = self._current()
        if p:
            self._checkpoint()
            for other in self.photos:
                other.filter, other.strength, other.adjust = p.filter, p.strength, dict(p.adjust)
            self._refresh()

    def _add_text(self):
        self._checkpoint()
        item = new_text()
        item["y"] = max(0.08, 0.92 - 0.08 * len(self.settings.texts))
        self.settings.texts = [*self.settings.texts, item]
        self.text_index = len(self.settings.texts) - 1
        self._sync_text_controls()
        self._draw_overlay()
        self._refresh()

    def _edit_text(self, key: str, value):
        if self.restoring or self.text_index is None:
            return
        self._checkpoint()
        texts = list(self.settings.texts)
        texts[self.text_index] = {**texts[self.text_index], key: value}
        self.settings.texts = texts
        self._refresh()

    def _edit_text_content(self):
        self._edit_text("text", self.text_entry.get())

    def _pick_text_color(self):
        if self.text_index is None:
            return
        c = colorchooser.askcolor(self.settings.texts[self.text_index]["color"])[1]
        if c:
            self._edit_text("color", c)

    def _pick_text_subcolor(self, key: str):
        if self.text_index is None:
            return
        cur = self.settings.texts[self.text_index].get(key, "#000000")
        c = colorchooser.askcolor(cur)[1]
        if c:
            self._edit_text(key, c)

    def _delete_text(self):
        if self.text_index is None:
            return
        self._checkpoint()
        self.settings.texts = [t for i, t in enumerate(self.settings.texts) if i != self.text_index]
        self.text_index = len(self.settings.texts) - 1 if self.settings.texts else None
        self._sync_text_controls()
        self._draw_overlay()
        self._refresh()

    # ---------- Render & Fare ----------
    def _refresh(self):
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(30, self._start_render)

    def _start_render(self):
        self.pending = None
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 50 or ch < 50:
            return
        s = self.settings
        self.factor = min((cw - 24) / s.width, (ch - 24) / s.height)
        small = replace(s, width=max(1, round(s.width * self.factor)),
                        height=max(1, round(s.height * self.factor)),
                        texts=[dict(t) for t in s.texts])
        self.preview_settings = small
        self.origin = ((cw - small.width) // 2, (ch - small.height) // 2)
        self.generation += 1
        gen = self.generation
        photos = [replace(p, adjust=dict(p.adjust)) for p in self.photos]
        thumbs = dict(self.thumbs)
        dragging_text = bool(self.drag and self.drag[0] == "text")

        def work():
            try:
                img = render(photos, small, loader=thumbs.__getitem__,
                             draw_texts=not dragging_text)
                self.results.put(("preview", gen, img))
            except Exception as err:
                log.exception("Önizleme hatası")
                self.results.put(("failed", str(err)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        while not self.results.empty():
            kind, *data = self.results.get()
            if kind == "preview" and data[0] == self.generation:
                self.tk_image = ImageTk.PhotoImage(data[1])
                self.canvas.delete("all")
                self.canvas.create_image(*self.origin, image=self.tk_image, anchor="nw")
                self._draw_overlay()
            elif kind == "loaded":
                loaded, errors = data
                if loaded:
                    self._checkpoint()
                for path, img in loaded:
                    self.thumbs[path] = img
                    self.photos.append(Photo(path))
                if self.photos and self.selected_idx is None:
                    self.selected_idx = 0
                self._rebuild_photo_list()
                self._sync_photo_controls()
                self._refresh()
                self.status_var.set("Sürükle: yer değiştir  •  Tekerlek: yakınlaştır  •  Ctrl+Z: geri al")
                if errors:
                    messagebox.showwarning("Uyarı", "\n".join(errors))
            elif kind == "saved":
                self.export_btn.configure(state="normal", text="Dışa Aktar")
                self.status_var.set(f"Kaydedildi: {data[0]}")
            elif kind == "failed":
                self.export_btn.configure(state="normal", text="Dışa Aktar")
                self.status_var.set(f"Hata: {data[0]}")
        self.after(40, self._poll)

    def _text_at(self, x: float, y: float) -> int | None:
        s = self.preview_settings or self.settings
        scale_x = s.width / max(self.settings.width, 1)
        scale_y = s.height / max(self.settings.height, 1)
        sx, sy = x * scale_x, y * scale_y
        for i in reversed(range(len(self.settings.texts))):
            item = self.settings.texts[i]
            if not item.get("text"):
                continue
            l, t, r, b = text_box(s, item)
            if l <= sx <= r and t <= sy <= b:
                return i
        return None

    def _draw_overlay(self):
        self.canvas.delete("overlay")
        self.canvas.delete("text_drag")
        ox, oy = self.origin
        rects = cell_rects(self.settings, len(self.photos)) if self.photos else []

        if self.selected_idx is not None and self.selected_idx < len(rects):
            l, t, r, b = (v * self.factor for v in rects[self.selected_idx])
            self.canvas.create_rectangle(
                l + ox, t + oy, r + ox, b + oy,
                outline=ACCENT, width=2, tags="overlay"
            )

        if (self.drag and self.drag[0] == "pan"
                and self.swap_target is not None
                and self.swap_target != self.drag[1]
                and self.swap_target < len(rects)):
            tl, tt, tr, tb = (v * self.factor for v in rects[self.swap_target])
            self.canvas.create_rectangle(
                tl + ox, tt + oy, tr + ox, tb + oy,
                outline="#38bdf8", width=3, dash=(8, 4), tags="overlay"
            )
            self.canvas.create_text(
                (tl + tr) / 2 + ox, (tt + tb) / 2 + oy,
                text="Yer değiştir", fill="#ffffff",
                font=("Arial", 13, "bold"), tags="overlay"
            )

        s = self.preview_settings or self.settings
        kx = self.settings.width / max(s.width, 1)
        ky = self.settings.height / max(s.height, 1)

        if self.snap_guides:
            left = ox
            top = oy
            right = ox + s.width * kx * self.factor
            bottom = oy + s.height * ky * self.factor
            if "v" in self.snap_guides:
                cx = (left + right) / 2
                self.canvas.create_line(
                    cx, top, cx, bottom,
                    fill="#38bdf8", width=1.5, dash=(5, 4), tags="overlay"
                )
            if "h" in self.snap_guides:
                cy = (top + bottom) / 2
                self.canvas.create_line(
                    left, cy, right, cy,
                    fill="#38bdf8", width=1.5, dash=(5, 4), tags="overlay"
                )

        if self.drag and self.drag[0] == "text":
            for item in self.settings.texts:
                if not item.get("text"):
                    continue
                px = item["x"] * s.width * kx * self.factor + ox
                py = item["y"] * s.height * ky * self.factor + oy
                font_px = max(10, round(item["size"] * unit(self.settings) * self.factor))
                tk_font = (item["font"], font_px, "bold" if "Kalın" in item["font"] else "normal")
                if int(item.get("box_alpha", 0)) > 0:
                    bl, bt, br, bb = text_box(s, item)
                    self.canvas.create_rectangle(
                        bl * kx * self.factor + ox, bt * ky * self.factor + oy,
                        br * kx * self.factor + ox, bb * ky * self.factor + oy,
                        fill=item.get("box_color", "#000000"), outline="", tags="text_drag"
                    )
                if item.get("shadow"):
                    off = max(1, round(font_px / 20))
                    self.canvas.create_text(px + off, py + off, text=item["text"],
                                            fill="#000000", font=tk_font, tags="text_drag")
                self.canvas.create_text(px, py, text=item["text"],
                                        fill=item["color"], font=tk_font, tags="text_drag")

        if self.text_index is not None and 0 <= self.text_index < len(self.settings.texts):
            item = self.settings.texts[self.text_index]
            if item.get("text"):
                l, t, r, b = text_box(s, item)
                self.canvas.create_rectangle(
                    l * kx * self.factor + ox, t * ky * self.factor + oy,
                    r * kx * self.factor + ox, b * ky * self.factor + oy,
                    outline="#f59e0b", width=2, dash=(6, 4), tags="overlay"
                )

    def _to_collage(self, e):
        return (e.x - self.origin[0]) / self.factor, (e.y - self.origin[1]) / self.factor

    def _cell_at(self, x, y):
        for i, (l, t, r, b) in enumerate(cell_rects(self.settings, len(self.photos))):
            if i < len(self.photos) and l <= x < r and t <= y < b:
                return i
        return None

    def _on_press(self, e):
        self.drag_id += 1
        self.text_drag_checkpointed = False
        self.snap_guides.clear()
        self.swap_target = None
        self.press_canvas_xy = (e.x, e.y)
        x, y = self._to_collage(e)

        text_idx = self._text_at(x, y)
        if text_idx is not None:
            self.text_index = text_idx
            self.tab_var.set("Yazı")
            self._switch_tab("Yazı")
            self._sync_text_controls()
            self.drag = ("text", text_idx, x, y)
            self.canvas.configure(cursor="fleur")
            self._draw_overlay()
            return

        if not self.photos:
            self._add_photos()
            return

        idx = self._cell_at(x, y)
        if idx is not None:
            self._select(idx)
            self.drag = ("pan", idx, x, y)

    def _on_drag(self, e):
        if not self.drag:
            return
        mode, idx, lx, ly = self.drag
        x, y = self._to_collage(e)
        dx, dy = x - lx, y - ly

        if mode == "text":
            if not 0 <= idx < len(self.settings.texts):
                return
            if not self.text_drag_checkpointed:
                self._checkpoint()
                self.text_drag_checkpointed = True
            item = self.settings.texts[idx]
            nx = min(max(item["x"] + dx / max(self.settings.width, 1), 0.02), 0.98)
            ny = min(max(item["y"] + dy / max(self.settings.height, 1), 0.02), 0.98)

            guides: set[str] = set()
            if abs(nx - 0.5) <= self.snap_threshold:
                nx = 0.5
                guides.add("v")
            if abs(ny - 0.5) <= self.snap_threshold:
                ny = 0.5
                guides.add("h")
            self.snap_guides = guides

            texts = list(self.settings.texts)
            texts[idx] = {**item, "x": nx, "y": ny}
            self.settings.texts = texts
            self.drag = (mode, idx, x, y)
            self._draw_overlay()
            return

        moved_px = 0.0
        if self.press_canvas_xy:
            moved_px = hypot(e.x - self.press_canvas_xy[0], e.y - self.press_canvas_xy[1])
        target = self._cell_at(x, y)
        if moved_px >= self.swap_threshold and target is not None and target != idx:
            if self.swap_target != target:
                self.swap_target = target
                self._draw_overlay()
            try:
                self.canvas.configure(cursor="exchange")
            except tk.TclError:
                self.canvas.configure(cursor="fleur")
            self.drag = (mode, idx, x, y)
            return

        if self.swap_target is not None:
            self.swap_target = None
            self.canvas.configure(cursor="")
        p = self.photos[idx]
        l, t, r, b = cell_rects(self.settings, len(self.photos))[idx]
        iw, ih = self.thumbs[p.path].size
        if p.rotation in (90, 270):
            iw, ih = ih, iw
        left, top, right, bottom = crop_box(p, (iw, ih), (r - l, b - t))
        w, h = right - left, bottom - top
        sc = photo_scale(p, (iw, ih), (r - l, b - t))
        p.cx = (min(max(left - dx / sc, 0), iw - w) + w / 2) / iw
        p.cy = (min(max(top - dy / sc, 0), ih - h) + h / 2) / ih
        self.drag = (mode, idx, x, y)
        self._refresh()

    def _on_release(self, _e):
        was_text_drag = bool(self.drag and self.drag[0] == "text")
        swap_pair = None
        if self.drag and self.drag[0] == "pan" and self.swap_target is not None:
            src = self.drag[1]
            dst = self.swap_target
            if 0 <= src < len(self.photos) and 0 <= dst < len(self.photos) and src != dst:
                swap_pair = (src, dst)
        self.drag = None
        self.swap_target = None
        self.press_canvas_xy = None
        self.text_drag_checkpointed = False
        self.snap_guides.clear()
        self.canvas.configure(cursor="")
        if swap_pair:
            src, dst = swap_pair
            self._checkpoint()
            self.photos[src], self.photos[dst] = self.photos[dst], self.photos[src]
            self.selected_idx = dst
            self._rebuild_photo_list()
            self._sync_photo_controls()
            self._refresh()
        elif was_text_drag:
            self._refresh()

    def _on_zoom(self, e, direction):
        idx = self._cell_at(*self._to_collage(e))
        if idx is None:
            return
        p = self.photos[idx]
        l, t, r, b = cell_rects(self.settings, len(self.photos))[idx]
        iw, ih = self.thumbs[p.path].size
        if p.rotation in (90, 270):
            iw, ih = ih, iw
        low = min_zoom((iw, ih), (r - l, b - t))
        p.zoom = min(max(max(p.zoom, low) * (1.1 if direction > 0 else 1 / 1.1), low), 5.0)
        self._refresh()

    # ---------- Proje & Dışa Aktarma ----------
    def _save_project(self):
        path = self.project_path or filedialog.asksaveasfilename(
            defaultextension=".kolaj", filetypes=[("Kolaj projesi", "*.kolaj")])
        if not path:
            return False
        data = {"photos": [asdict(p) for p in self.photos], "settings": asdict(self.settings)}
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except OSError as err:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            messagebox.showerror("Hata", f"Proje kaydedilemedi: {err}")
            return False
        self.project_path = path
        self.saved_state = self._snapshot()
        self.status_var.set(f"Proje kaydedildi: {Path(path).name}")
        return True

    def _open_project(self):
        path = filedialog.askopenfilename(filetypes=[("Kolaj projesi", "*.kolaj")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            photos = [Photo(**item) for item in data["photos"]]
            settings = Settings(**data["settings"])
        except (OSError, ValueError, KeyError, TypeError) as err:
            messagebox.showerror("Hata", f"Proje açılamadı: {err}")
            return
        thumbs = {}
        missing = []
        for p in photos:
            try:
                thumbs[p.path] = load_image(p.path, 1400)
            except ValueError as err:
                missing.append(str(err))
        self.thumbs.update(thumbs)
        self.photos = [p for p in photos if p.path in self.thumbs]
        self.settings = settings
        self.project_path = None if missing else path
        self.selected_idx = 0 if self.photos else None
        self.text_index = 0 if self.settings.texts else None
        self.saved_state = self._snapshot()
        self._rebuild_photo_list()
        self._sync_all()
        self._refresh()
        if missing:
            messagebox.showwarning("Eksik fotoğraflar", "\n".join(missing))

    def _export(self):
        if not self.photos:
            messagebox.showinfo("Bilgi", "Önce fotoğraf ekleyin.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".jpg", filetypes=[("JPEG", "*.jpg"), ("PNG", "*.png")])
        if not path:
            return
        self.export_btn.configure(state="disabled", text="Kaydediliyor…")
        photos = [replace(p, adjust=dict(p.adjust)) for p in self.photos]
        settings = replace(self.settings, texts=[dict(t) for t in self.settings.texts])

        def work():
            try:
                save_image(render(photos, settings), path)
                self.results.put(("saved", path))
            except Exception as err:
                log.exception("Kaydetme hatası")
                self.results.put(("failed", str(err)))

        threading.Thread(target=work, daemon=True).start()

    def _load_preferences(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            values = {k: data[k] for k in REMEMBER if k in data
                      and type(data[k]) is type(getattr(self.settings, k))}
            self.settings = replace(self.settings, **values)
            if self.settings.layout not in LAYOUTS:
                self.settings.layout = "Otomatik"
            self.folder = str(data.get("folder", self.folder))
        except (OSError, ValueError, TypeError):
            pass

    def _save_preferences(self):
        data = {k: getattr(self.settings, k) for k in REMEMBER} | {"folder": self.folder}
        try:
            SETTINGS_FILE.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    def _crash(self, kind, value, trace):
        log.error("Beklenmeyen hata", exc_info=(kind, value, trace))
        messagebox.showerror("Hata", f"{value}\n\nAyrıntı: {LOG_FILE}")

    def _on_close(self):
        if self._snapshot() != self.saved_state:
            ans = messagebox.askyesnocancel("Kaydedilmemiş değişiklikler",
                                            "Projeyi kaydetmek ister misiniz?")
            if ans is None:
                return
            if ans and not self._save_project():
                return
        self._save_preferences()
        self.destroy()


def main():
    logging.basicConfig(filename=LOG_FILE, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    app = CollageApp()
    app.mainloop()


if __name__ == "__main__":
    main()