"""Brand tokens: colours derived from one brand hex, fonts, and the checks that keep them legible."""
from __future__ import annotations

import base64
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "assets" / "fonts"
WHITE = "#FFFFFF"
# Status colours never change with the brand: red must mean the same thing in every report.
STATUS = {"good": "#1E7A46", "warn": "#9A6200", "bad": "#B42318"}
STATUS_TINT = {"good": "#E7F3EC", "warn": "#FBF1DD", "bad": "#FBEAE8"}


class ThemeError(ValueError):
    pass


def rgb(hex_color: str) -> tuple[int, int, int]:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", hex_color or ""):
        raise ThemeError(f"Colour must look like #0B4F63, got {hex_color!r}")
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def mix(a: str, b: str, share_b: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * share_b):02X}" for x, y in zip(rgb(a), rgb(b)))


def luminance(color: str) -> float:
    channel = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb(color)]
    return 0.2126 * channel[0] + 0.7152 * channel[1] + 0.0722 * channel[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def darken_until(color: str, background: str, target: float) -> str:
    """A pale brand colour stays recognisable but becomes readable as text."""
    for step in range(21):
        candidate = mix(color, "#000000", step / 20)
        if contrast(candidate, background) >= target:
            return candidate
    return "#000000"


def ink_on(fill: str) -> str:
    return WHITE if contrast(WHITE, fill) >= 4.5 or contrast(WHITE, fill) > contrast("#14191D", fill) else "#14191D"


def _oklab(color: str, matrix=None) -> tuple[float, float, float]:
    linear = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb(color)]
    if matrix:
        linear = [min(1, max(0, sum(m * c for m, c in zip(row, linear)))) for row in matrix]
    r, g, b = linear
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s)


# Machado et al. 2009, severity 1.0, linear RGB
_CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.01182, 0.04294, 0.968881)),
}


def color_distance(a: str, b: str, vision: str | None = None) -> float:
    matrix = _CVD[vision] if vision else None
    return 100 * sum((x - y) ** 2 for x, y in zip(_oklab(a, matrix), _oklab(b, matrix))) ** 0.5


def palette_problems(colors: list[str]) -> list[str]:
    problems = []
    for index, color in enumerate(colors):
        if contrast(color, WHITE) < 3:
            problems.append(f"{color} is too pale on white ({contrast(color, WHITE):.1f}:1, needs 3:1)")
        if index and color_distance(colors[index - 1], color) < 15:
            problems.append(f"{colors[index - 1]} and {color} look alike")
        for vision in _CVD if index else ():
            if color_distance(colors[index - 1], color, vision) < 8:
                problems.append(f"{colors[index - 1]} and {color} merge for {vision} colour blindness")
    return problems


def load_theme(value, base: Path) -> dict:
    """`theme` in the spec: a preset name, a path to a brand JSON, or an inline object with overrides."""
    if isinstance(value, dict):
        settings = {**_read_preset(value.get("preset", "petrol"), base), **{k: v for k, v in value.items() if k != "preset"}}
    else:
        settings = _read_preset(value or "petrol", base)
    brand = settings["brand"].upper()
    ink = settings.get("ink", "#17212B")
    categorical = settings.get("categorical") or _read_preset("petrol", base)["categorical"]
    problems = palette_problems(categorical)
    if contrast(ink, WHITE) < 10:
        problems.append(f"ink {ink} is too pale for body text")
    if problems:
        raise ThemeError("Theme colours fail: " + "; ".join(problems))
    fonts = {"heading": "Archivo-Narrow", "body": "PublicSans", **settings.get("fonts", {})}
    logo = settings.get("logo")
    return {
        "name": settings.get("name", "Custom"), "brand": brand, "ink": ink, "categorical": categorical,
        "brand_ink": darken_until(brand, WHITE, 5.5), "on_brand": ink_on(brand),
        "soft": mix(ink, WHITE, 0.32), "muted": mix(ink, WHITE, 0.36), "line": mix(ink, WHITE, 0.84),
        "context": mix(ink, WHITE, 0.70), "tint": mix(brand, WHITE, 0.935), "tint2": mix(brand, WHITE, 0.86),
        "fonts": {role: resolve_font(family, base) for role, family in fonts.items()},
        "logo": _data_uri(_find(logo, base)) if logo else None,
        "status": STATUS, "status_tint": STATUS_TINT,
    }


def _find(name: str, base: Path) -> Path:
    path = (base / name).resolve()
    if not path.is_file():
        raise ThemeError(f"File not found: {path}")
    return path


def _read_preset(name: str, base: Path) -> dict:
    path = ROOT / "themes" / f"{name}.json"
    if not path.is_file():
        path = (base / name).resolve()
    if not path.is_file():
        presets = ", ".join(sorted(p.stem for p in (ROOT / "themes").glob("*.json")))
        raise ThemeError(f"Unknown theme {name!r}. Presets: {presets}, or give a path to a brand JSON")
    settings = json.loads(path.read_text(encoding="utf-8"))
    if "preset" in settings:
        settings = {**_read_preset(settings["preset"], base), **{k: v for k, v in settings.items() if k != "preset"}}
    if settings.get("logo") and path.parent != ROOT / "themes":
        settings["logo"] = str((path.parent / settings["logo"]).resolve())
    return settings


def resolve_font(value, base: Path) -> dict:
    """A bundled family name, or {"family": "...", "files": {"400": "a.ttf", "700": "b.ttf"}}."""
    if isinstance(value, dict):
        files = {int(weight): _find(name, base) for weight, name in value["files"].items()}
        return {"family": value["family"], "files": files}
    files = {int(path.stem.rsplit("-", 1)[1]): path for path in FONT_DIR.glob(f"{value}-*.ttf")}
    if not files:
        bundled = sorted({p.stem.rsplit("-", 1)[0] for p in FONT_DIR.glob("*.ttf")})
        raise ThemeError(f"Unknown font {value!r}. Bundled: {', '.join(bundled)}, or give family + files")
    return {"family": value, "files": files}


def _data_uri(path: Path) -> str:
    kinds = {".ttf": "font/ttf", ".otf": "font/otf", ".woff2": "font/woff2", ".svg": "image/svg+xml",
             ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    if path.suffix.lower() not in kinds:
        raise ThemeError(f"Unsupported file type: {path.name}")
    return f"data:{kinds[path.suffix.lower()]};base64,{base64.b64encode(path.read_bytes()).decode()}"


def font_faces(theme: dict) -> str:
    faces, seen = [], set()
    for font in theme["fonts"].values():
        for weight, path in font["files"].items():
            if (font["family"], weight) in seen:
                continue
            seen.add((font["family"], weight))
            faces.append(f"@font-face{{font-family:'{font['family']}';font-weight:{weight};src:url({_data_uri(path)})}}")
    return "\n".join(faces)


@lru_cache(maxsize=None)
def _pil_font(path: str):
    from PIL import ImageFont
    return ImageFont.truetype(path, 1000)


def text_width(theme: dict, text: str, size: float, weight: int = 400, role: str = "body") -> float:
    """Real advance width from the font file, so chart labels are placed by measurement, not by guess."""
    files = theme["fonts"][role]["files"]
    path = files[min(files, key=lambda w: abs(w - weight))]
    return _pil_font(str(path)).getlength(str(text)) * size / 1000
