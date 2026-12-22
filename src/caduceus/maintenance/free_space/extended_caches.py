"""Locais definidos de cache regenerável e registos antigos das aplicações adicionais.

Os perfis, cookies, projetos, autosaves, jogos, licenças e recursos de utilizador ficam fora.
As aplicações têm de estar fechadas; não se termina nenhum processo.
"""

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.free_space.cleaner import Location


def web_cache(root: str, category: str, processes: tuple[str, ...]) -> tuple[Location, ...]:
    return tuple(
        Location(rf"{root}\{name}", category, processes=processes)
        for name in ("Cache", "Code Cache", "GPUCache")
    )


def logs(root: str, category: str, processes: tuple[str, ...], pattern: str = "*.log") -> Location:
    return Location(
        root,
        category,
        pattern=pattern,
        files_only=True,
        min_age_hours=LOG_MIN_AGE_HOURS,
        processes=processes,
    )


_EA = ("EADesktop", "EALaunchHelper", "EABackgroundService")
_BATTLE = ("Battle.net", "Agent", "BlizzardBrowser")
_GOG = ("GalaxyClient", "GalaxyClientService", "GalaxyClient Helper")
_RIOT = ("RiotClientServices", "RiotClientUx", "RiotClientUxRender")
_ROCKSTAR = ("Launcher", "LauncherPatcher", "SocialClubHelper", "RockstarService")
_RESOLVE = ("Resolve", "Fusion", "fuscript")
_CAPCUT = ("CapCut", "CapCut.exe", "CapCutRender", "CapCutHelper")
_AFTER_EFFECTS = ("AfterFX", "aerender", "aerendercore", "Adobe Media Encoder")
_BLENDER = ("blender",)
_AUTODESK = (
    "acad",
    "revit",
    "AdskAccess",
    "AdskAccessService",
    "AdskAccessCore",
    "AdskInstaller",
    "Installer",
    "setup",
)
_SKETCHUP = ("SketchUp", "LayOut", "Style Builder")
_OFFICE = ("WINWORD", "EXCEL", "POWERPNT", "OUTLOOK", "ONENOTE", "MSACCESS")
_OFFICE_WEBVIEW = r"%LOCALAPPDATA%\Microsoft\Office\16.0\Wef\webview2"
_CLIPCHAMP = r"%LOCALAPPDATA%\Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState"
_AFFINITY = (
    "Designer",
    "Photo",
    "Publisher",
    "Affinity",
    "AffinityDesigner",
    "AffinityPhoto",
    "AffinityPublisher",
)

_ROBLOX = ("RobloxPlayerBeta", "RobloxStudioBeta")
_PLAYNITE = ("Playnite.DesktopApp", "Playnite.FullscreenApp", "CefSharp.BrowserSubprocess")
_DOLPHIN = ("Dolphin",)
_KODI = ("kodi",)

# O que pode custar trabalho ou descargas grandes a repor: cada um na sua linha da lista, para só
# sair quando é escolhido
_COSTLY_LOCATIONS = (
    # Pode ter bibliotecas instaladas localmente, que não se voltam a descarregar
    Location(r"%USERPROFILE%\.m2\repository", "category.app_maven"),
    # Cada modelo sai inteiro, com os atalhos que apontam para os seus ficheiros
    *(
        Location(
            r"%USERPROFILE%\.cache\huggingface\hub",
            "category.app_hugging_face",
            pattern=pattern,
            whole=True,
        )
        for pattern in ("models--*", "datasets--*")
    ),
    Location(r"%USERPROFILE%\.cache\torch\hub", "category.app_pytorch"),
    # A base de dados está dentro da pasta `p`: sai tudo junto ou nada
    Location(
        r"%USERPROFILE%\.conan2",
        "category.app_conan",
        pattern="p",
        whole=True,
        processes=("conan",),
    ),
)

APP_LOCATIONS = (
    *_COSTLY_LOCATIONS,
    *(
        Location(rf"%LOCALAPPDATA%\Roblox\{folder}", "category.app_roblox", processes=_ROBLOX)
        for folder in ("logs", "Downloads")
    ),
    *web_cache(r"%APPDATA%\Playnite\browsercache", "category.app_playnite", _PLAYNITE),
    logs(r"%APPDATA%\itch\logs", "category.app_itch", ("itch",), "*"),
    *(
        Location(
            rf"{root}\Dolphin Emulator\Cache\Shaders",
            "category.app_dolphin",
            processes=_DOLPHIN,
        )
        for root in (r"%USERPROFILE%\Documents", "%APPDATA%")
    ),
    Location(
        r"%USERPROFILE%\Documents\PCSX2\cache",
        "category.app_pcsx2",
        processes=("pcsx2", "pcsx2-qt", "pcsx2-qtx64"),
    ),
    Location(r"%LOCALAPPDATA%\Godot", "category.app_godot", processes=("Godot",)),
    # Só as pré-visualizações normais: as inteligentes servem para editar sem os originais
    Location(
        r"%USERPROFILE%\Pictures\Lightroom",
        "category.app_lightroom",
        pattern="*Catalog Previews.lrdata",
        whole=True,
        processes=("Lightroom",),
    ),
    # As miniaturas e a base de dados que as indexa saem juntas
    Location(r"%APPDATA%\Kodi\userdata\Thumbnails", "category.app_kodi", processes=_KODI),
    Location(
        r"%APPDATA%\Kodi\userdata\Database",
        "category.app_kodi",
        pattern="Textures*.db",
        files_only=True,
        processes=_KODI,
    ),
    Location(
        r"%LOCALAPPDATA%\Plex Media Server\Cache\PhotoTranscoder",
        "category.app_plex",
        processes=("Plex Media Server",),
    ),
    Location(
        r"%APPDATA%\stremio\stremio-server\stremio-cache",
        "category.app_stremio",
        processes=("stremio", "stremio-runtime"),
    ),
    Location(r"%LOCALAPPDATA%\EADesktop\cache", "category.app_ea", processes=_EA),
    *web_cache(r"%LOCALAPPDATA%\EADesktop\QtWebEngine\Default", "category.app_ea", _EA),
    Location(r"%LOCALAPPDATA%\Electronic Arts\EA Desktop\Cache", "category.app_ea", processes=_EA),
    logs(r"%LOCALAPPDATA%\Electronic Arts\EA Desktop\Logs", "category.app_ea", _EA),
    Location(r"%LOCALAPPDATA%\Battle.net\Cache", "category.app_battle_net", processes=_BATTLE),
    *web_cache(
        r"%LOCALAPPDATA%\Battle.net\BrowserCaches\common", "category.app_battle_net", _BATTLE
    ),
    Location(
        r"%LOCALAPPDATA%\Blizzard Entertainment\Battle.net\Cache",
        "category.app_battle_net",
        processes=_BATTLE,
    ),
    logs(r"%LOCALAPPDATA%\Battle.net\Logs", "category.app_battle_net", _BATTLE),
    logs(r"%PROGRAMDATA%\GOG.com\Galaxy\logs", "category.app_gog", _GOG),
    *web_cache(r"%LOCALAPPDATA%\GOG.com\Galaxy\webcache", "category.app_gog", _GOG),
    Location(
        r"%LOCALAPPDATA%\Riot Games\Riot Client\Logs",
        "category.app_riot",
        min_age_hours=LOG_MIN_AGE_HOURS,
        processes=_RIOT,
    ),
    *web_cache(r"%APPDATA%\riot-client-ux", "category.app_riot", _RIOT),
    logs(r"%USERPROFILE%\Documents\Rockstar Games\Launcher", "category.app_rockstar", _ROCKSTAR),
    logs(r"%USERPROFILE%\Documents\Rockstar Games\Social Club", "category.app_rockstar", _ROCKSTAR),
    *web_cache(
        r"%LOCALAPPDATA%\Rockstar Games\Launcher\webcache", "category.app_rockstar", _ROCKSTAR
    ),
    logs(
        r"%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\logs",
        "category.app_resolve",
        _RESOLVE,
    ),
    logs(
        r"%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\logs",
        "category.app_resolve",
        _RESOLVE,
    ),
    *web_cache(r"%LOCALAPPDATA%\CapCut\User Data", "category.app_capcut", _CAPCUT),
    logs(r"%LOCALAPPDATA%\CapCut\User Data\Logs", "category.app_capcut", _CAPCUT),
    Location(
        r"%LOCALAPPDATA%\CapCut\User Data\Cache\MotionBlurCache",
        "category.app_capcut",
        processes=_CAPCUT,
    ),
    Location(
        r"%LOCALAPPDATA%\Temp\Adobe\After Effects\*\Disk Cache - *.noindex",
        "category.app_after_effects",
        processes=_AFTER_EFFECTS,
    ),
    Location(
        r"%LOCALAPPDATA%\Blender Foundation\Blender\Cache",
        "category.app_blender",
        processes=_BLENDER,
    ),
    logs(r"%LOCALAPPDATA%\Autodesk\ODIS\logs", "category.app_autodesk", _AUTODESK),
    *web_cache(r"%APPDATA%\SketchUp\SketchUp*\WebCache", "category.app_sketchup", _SKETCHUP),
    *web_cache(r"%LOCALAPPDATA%\SketchUp\SketchUp*\WebCache", "category.app_sketchup", _SKETCHUP),
    logs(
        r"%LOCALAPPDATA%\SketchUp\SketchUp*\SketchUp",
        "category.app_sketchup",
        _SKETCHUP,
        "*log-sketchup.txt",
    ),
    *(
        logs(rf"%APPDATA%\Affinity\{app}\*", "category.app_affinity", _AFFINITY, "Log.txt")
        for app in ("Designer", "Photo", "Publisher")
    ),
    *(
        logs(
            rf"%APPDATA%\Affinity\{app}\*\CrashReports", "category.app_affinity", _AFFINITY, "*.dmp"
        )
        for app in ("Designer", "Photo", "Publisher")
    ),
    # A base de dados da cache não se pode apagar a meias, por isso não tem idade mínima
    Location(
        r"%USERPROFILE%\AppData\LocalLow\Google\GoogleEarth\Cache",
        "category.app_google_earth",
        min_age_hours=0,
        keep=("pro_cookies.dat",),
        processes=("googleearth",),
    ),
    # Do Office só saem as caches: a pasta `Wef` também tem os suplementos instalados à mão
    *(
        location
        for depth in (r"*", r"*\*", r"*\*\*")
        for location in web_cache(
            rf"{_OFFICE_WEBVIEW}\{depth}\EBWebView\Default", "category.app_office", _OFFICE
        )
    ),
    *web_cache(rf"{_CLIPCHAMP}\EBWebView\Default", "category.app_clipchamp", ("Clipchamp",)),
    *web_cache(r"%LOCALAPPDATA%\Microsoft\Olk\EBWebView\Default", "category.app_outlook", ("olk",)),
    logs(r"%LOCALAPPDATA%\Microsoft\Olk\logs", "category.app_outlook", ("olk",)),
    *web_cache(r"%LOCALAPPDATA%\Claude-Data\claude_*", "category.app_claude", ("claude",)),
    logs(r"%LOCALAPPDATA%\Claude\logs", "category.app_claude", ("claude",)),
    Location(
        r"%LOCALAPPDATA%\com.teraflopping.xrevive\logs",
        "category.app_xrevive",
        min_age_hours=LOG_MIN_AGE_HOURS,
        processes=("xrevive",),
    ),
    *web_cache(r"%APPDATA%\MongoDB Compass", "category.app_mongodb_compass", ("MongoDBCompass",)),
)

_TOR = ("firefox", "tor", "torbrowser")
_ARC = ("Arc", "ArcBrowser")
BROWSER_LOCATIONS = (
    *(
        Location(rf"%LOCALAPPDATA%\{folder}\Profiles\*\cache2", label, processes=(process,))
        for folder, label, process in (
            ("zen", "category.browser_zen", "zen"),
            ("Floorp", "category.browser_floorp", "floorp"),
            ("Thunderbird", "category.app_thunderbird", "thunderbird"),
        )
    ),
    *(
        Location(
            rf"{root}\Tor Browser\Browser\TorBrowser\Data\Browser\{profile}\{cache}",
            "category.browser_tor",
            processes=_TOR,
        )
        for root in (r"%USERPROFILE%\Desktop", r"%USERPROFILE%\Downloads", "%LOCALAPPDATA%")
        for profile in ("profile.default", r"Caches\profile.default")
        for cache in ("cache2", "startupCache")
    ),
    *(
        Location(
            rf"{root}\LibreWolf\Profiles\*\cache2",
            "category.browser_librewolf",
            processes=("librewolf",),
        )
        for root in ("%LOCALAPPDATA%", "%APPDATA%")
    ),
    *(
        Location(
            rf"{root}\Waterfox\Profiles\*\cache2",
            "category.browser_waterfox",
            processes=("waterfox",),
        )
        for root in ("%LOCALAPPDATA%", "%APPDATA%")
    ),
    *web_cache(
        r"%LOCALAPPDATA%\Packages\TheBrowserCompany.Arc_*\LocalCache\Local\Arc\User Data\*",
        "category.browser_arc",
        _ARC,
    ),
    *web_cache(r"%LOCALAPPDATA%\Arc\User Data\*", "category.browser_arc", _ARC),
)
