r"""
Limpar as caches dos navegadores

Apaga as caches dos navegadores instalados (Chrome, Edge, Brave, Vivaldi, Opera, Opera GX e
Firefox, Tor Browser, LibreWolf, Waterfox e Arc), dos perfis conhecidos: a cache de páginas,
código e gráficos. Preserva cookies, palavras-passe, histórico, extensões e armazenamento offline.
Os navegadores abertos são ignorados.
"""

from dataclasses import replace

from caduceus.maintenance.actions import Outcome, Report
from caduceus.maintenance.free_space.cleaner import (
    Location,
    chromium_caches,
    clean_locations,
    estimate_locations,
)
from caduceus.maintenance.free_space.extended_caches import BROWSER_LOCATIONS

_CATEGORY = "category.browser_cache"
_OPERA = r"%LOCALAPPDATA%\Opera Software\Opera Stable"
_OPERA_GX = r"%LOCALAPPDATA%\Opera Software\Opera GX Stable"
# As caches gráficas (shaders e WebGPU) ficam na raiz do navegador, ao lado dos perfis, e o
# navegador volta a criá-las. A `GraphiteDawnCache` e a `DawnGraphiteCache` são pastas distintas
# (as versões recentes usam a segunda)
_SHADER_FOLDERS = (
    "GrShaderCache",
    "ShaderCache",
    "GraphiteDawnCache",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
    "GPUPersistentCache",
)
_CHROMIUM_ROOTS = (
    r"%LOCALAPPDATA%\Google\Chrome\User Data",
    r"%LOCALAPPDATA%\Microsoft\Edge\User Data",
    r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data",
    r"%LOCALAPPDATA%\Vivaldi\User Data",
    _OPERA,
    _OPERA_GX,
)
_LEGACY_LOCATIONS = (
    *(
        Location(rf"{root}\{folder}", _CATEGORY)
        for root in _CHROMIUM_ROOTS
        for folder in _SHADER_FOLDERS
    ),
    *chromium_caches(r"%LOCALAPPDATA%\Google\Chrome\User Data\*", _CATEGORY),
    *chromium_caches(r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*", _CATEGORY),
    *chromium_caches(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\*", _CATEGORY),
    *chromium_caches(r"%LOCALAPPDATA%\Vivaldi\User Data\*", _CATEGORY),
    *chromium_caches(_OPERA, _CATEGORY),
    *chromium_caches(_OPERA + r"\Default", _CATEGORY),
    *chromium_caches(_OPERA_GX, _CATEGORY),
    *chromium_caches(_OPERA_GX + r"\Default", _CATEGORY),
    Location(r"%LOCALAPPDATA%\Mozilla\Firefox\Profiles\*\cache2", _CATEGORY),
)
_BROWSERS = (
    (_CHROMIUM_ROOTS[0], "chrome", "chrome"),
    (_CHROMIUM_ROOTS[1], "edge", "msedge"),
    (_CHROMIUM_ROOTS[2], "brave", "brave"),
    (_CHROMIUM_ROOTS[3], "vivaldi", "vivaldi"),
    (_OPERA_GX, "opera_gx", "opera"),
    (_OPERA, "opera", "opera"),
    (r"%LOCALAPPDATA%\Mozilla\Firefox", "firefox", "firefox"),
)
LOCATIONS = (
    tuple(
        replace(location, label_key=f"category.browser_{name}", processes=(process,))
        for location in _LEGACY_LOCATIONS
        for root, name, process in _BROWSERS
        if location.path.startswith(root + "\\")
    )
    + BROWSER_LOCATIONS
)


def clean_browser_caches(report: Report) -> Outcome:
    return clean_locations(LOCATIONS, report)


def estimate_browser_caches() -> int:
    return estimate_locations(LOCATIONS)
