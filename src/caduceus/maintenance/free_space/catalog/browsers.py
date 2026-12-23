"""
Catálogo de navegadores

Os navegadores (e o Thunderbird) cujas caches de páginas, código e gráficos se limpam, pela ordem
da lista. Cookies, palavras-passe, histórico, extensões e armazenamento offline ficam. Os que
estão abertos são ignorados.
"""

from caduceus.maintenance.free_space.catalog.software import (
    Software,
    folders,
    locations_of,
    web_cache,
)
from caduceus.maintenance.free_space.cleaner import Location

# As caches gráficas (shaders e WebGPU) e a dos componentes descarregados ficam na raiz do
# navegador, ao lado dos perfis, e o navegador volta a criá-las. A `GraphiteDawnCache` e a
# `DawnGraphiteCache` são pastas distintas (as versões recentes usam a segunda)
_ROOT_CACHE_FOLDERS = (
    "component_crx_cache",
    "GrShaderCache",
    "ShaderCache",
    "GraphiteDawnCache",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
    "GPUPersistentCache",
)
# Do Firefox, a `shader-cache` fica no perfil em `%APPDATA%` e as outras no de `%LOCALAPPDATA%`
_GECKO_CACHES = ("cache2", "startupCache", "shader-cache")
_CHROME = r"%LOCALAPPDATA%\Google\Chrome\User Data"
_EDGE = r"%LOCALAPPDATA%\Microsoft\Edge\User Data"
_BRAVE = r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data"
_VIVALDI = r"%LOCALAPPDATA%\Vivaldi\User Data"
_OPERA = r"%LOCALAPPDATA%\Opera Software\Opera Stable"
_OPERA_GX = r"%LOCALAPPDATA%\Opera Software\Opera GX Stable"
_ARC_STORE = r"%LOCALAPPDATA%\Packages\TheBrowserCompany.Arc_*\LocalCache\Local\Arc\User Data"


def _chromium(label_key: str, name: str, process: str, root: str, *profiles: str) -> Software:
    """Um navegador baseado no Chromium: as caches gráficas da raiz e as de cada perfil."""
    caches = (location for profile in profiles for location in web_cache(profile))
    return Software(
        label_key, name, (*folders(root, *_ROOT_CACHE_FOLDERS), *caches), processes=(process,)
    )


def _gecko(
    label_key: str, name: str, process: str, folder: str, uninstall_name: str = ""
) -> Software:
    """Um programa baseado no Firefox, com as caches em cada perfil."""
    return Software(
        label_key,
        name,
        tuple(
            location
            for root in ("%LOCALAPPDATA%", "%APPDATA%")
            for location in folders(rf"{root}\{folder}\Profiles\*", *_GECKO_CACHES)
        ),
        processes=(process,),
        uninstall_name=uninstall_name,
    )


SOFTWARE = (
    _chromium("category.browser_chrome", "Chrome", "chrome", _CHROME, rf"{_CHROME}\*"),
    _chromium("category.browser_edge", "Edge", "msedge", _EDGE, rf"{_EDGE}\*"),
    _chromium("category.browser_brave", "Brave", "brave", _BRAVE, rf"{_BRAVE}\*"),
    _chromium("category.browser_vivaldi", "Vivaldi", "vivaldi", _VIVALDI, rf"{_VIVALDI}\*"),
    # O perfil do Opera pode ser a própria raiz
    _chromium("category.browser_opera", "Opera", "opera", _OPERA, _OPERA, rf"{_OPERA}\Default"),
    _chromium(
        "category.browser_opera_gx",
        "Opera GX",
        "opera",
        _OPERA_GX,
        _OPERA_GX,
        rf"{_OPERA_GX}\Default",
    ),
    _gecko("category.browser_firefox", "Firefox", "firefox", r"Mozilla\Firefox"),
    _gecko("category.browser_zen", "Zen", "zen", "zen"),
    _gecko("category.browser_floorp", "Floorp", "floorp", "Floorp"),
    _gecko(
        "category.app_thunderbird",
        "Thunderbird cache",
        "thunderbird",
        "Thunderbird",
    ),
    Software(
        "category.browser_tor",
        "Tor Browser",
        tuple(
            Location(rf"{root}\Tor Browser\Browser\TorBrowser\Data\Browser\{profile}\{cache}")
            for root in (r"%USERPROFILE%\Desktop", r"%USERPROFILE%\Downloads", "%LOCALAPPDATA%")
            for profile in ("profile.default", r"Caches\profile.default")
            for cache in ("cache2", "startupCache")
        ),
        processes=("firefox", "tor", "torbrowser"),
    ),
    _gecko(
        "category.browser_librewolf",
        "LibreWolf",
        "librewolf",
        "LibreWolf",
        uninstall_name="librewolf",
    ),
    _gecko(
        "category.browser_waterfox",
        "Waterfox",
        "waterfox",
        "Waterfox",
        uninstall_name="waterfox",
    ),
    Software(
        "category.browser_arc",
        "Arc",
        (*web_cache(rf"{_ARC_STORE}\*"), *web_cache(r"%LOCALAPPDATA%\Arc\User Data\*")),
        processes=("Arc", "ArcBrowser"),
        uninstall_name="arc",
    ),
)

LOCATIONS = locations_of(SOFTWARE)
