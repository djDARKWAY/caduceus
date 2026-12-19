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
_AFFINITY = (
    "Designer",
    "Photo",
    "Publisher",
    "Affinity",
    "AffinityDesigner",
    "AffinityPhoto",
    "AffinityPublisher",
)

APP_LOCATIONS = (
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
)

_TOR = ("firefox", "tor", "torbrowser")
_ARC = ("Arc", "ArcBrowser")
BROWSER_LOCATIONS = (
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
