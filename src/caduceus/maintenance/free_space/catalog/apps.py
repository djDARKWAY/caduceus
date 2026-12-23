"""
Catálogo de aplicações

As aplicações cujas caches e registos se limpam, uma por entrada e pela ordem da lista. Os perfis,
cookies, projetos, autosaves, jogos, licenças e recursos do utilizador ficam de fora. As
aplicações têm de estar fechadas; não se termina nenhum processo.
"""

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.free_space.catalog.software import (
    Software,
    folders,
    locations_of,
    logs,
    web_cache,
)
from caduceus.maintenance.free_space.cleaner import Location

_NEW_TEAMS = r"%LOCALAPPDATA%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams"
_SPOTIFY = r"%LOCALAPPDATA%\Spotify"
_SPOTIFY_STORE = r"%LOCALAPPDATA%\Packages\SpotifyAB.SpotifyMusic_zpdnekdrzrea0\LocalCache\Spotify"
_TELEGRAM = r"%APPDATA%\Telegram Desktop\tdata\user_data"
_VSCODE = r"%APPDATA%\Code"
_STEAM = r"%PROGRAMFILES(X86)%\Steam"
_TIKTOK = r"%APPDATA%\TikTok LIVE Studio"
_OFFICE_WEBVIEW = r"%LOCALAPPDATA%\Microsoft\Office\16.0\Wef\webview2"
_CLIPCHAMP = r"%LOCALAPPDATA%\Packages\Clipchamp.Clipchamp_yxz26nhyzhsrt\LocalState"
_NVIDIA = r"%LOCALAPPDATA%\NVIDIA Corporation"
# Na pasta `CefCache` também há o perfil (cookies e sessão): só saem as caches
_NVIDIA_CACHES = (
    "component_crx_cache",
    "GrShaderCache",
    "GraphiteDawnCache",
    "ShaderCache",
    r"Default\Cache",
    r"Default\Code Cache",
    r"Default\GPUCache",
)
_AFFINITY_APPS = ("Designer", "Photo", "Publisher")

SOFTWARE = (
    # Do electron-updater só sai o que ele descarregou: a pasta pode ter mais coisas da aplicação
    Software(
        "category.app_update_leftovers",
        "App update installers",
        (
            Location(r"%LOCALAPPDATA%\SquirrelTemp", min_age_hours=24),
            Location(r"%LOCALAPPDATA%\*-updater\pending"),
            Location(r"%LOCALAPPDATA%\*-updater", pattern="installer.exe", files_only=True),
            Location(r"%LOCALAPPDATA%\*-updater", pattern="package.7z", files_only=True),
        ),
        processes=("Update", "Squirrel", "msiexec", "installer", "setup"),
    ),
    Software(
        "category.app_discord",
        "Discord cache",
        (
            *web_cache(r"%APPDATA%\discord"),
            Location(r"%APPDATA%\discord\logs"),
            Location(r"%LOCALAPPDATA%\Discord\phoenix\logs"),
        ),
        processes=("Discord", "DiscordCanary", "DiscordPTB"),
        uninstall_name="discord",
    ),
    Software(
        "category.app_slack",
        "Slack cache",
        web_cache(r"%APPDATA%\Slack"),
        processes=("slack",),
        uninstall_name="slack",
    ),
    Software(
        "category.app_signal",
        "Signal cache",
        web_cache(r"%APPDATA%\Signal"),
        processes=("Signal",),
    ),
    Software(
        "category.app_google_drive",
        "Google Drive logs",
        (Location(r"%LOCALAPPDATA%\Google\DriveFS\Logs"),),
        processes=("GoogleDriveFS",),
    ),
    Software(
        "category.app_ubisoft",
        "Ubisoft Connect cache",
        (Location(r"%LOCALAPPDATA%\Ubisoft Game Launcher\cache"),),
        processes=("upc", "UbisoftConnect", "UplayWebCore"),
    ),
    Software(
        "category.app_vscode",
        "VS Code cache",
        (
            *web_cache(_VSCODE),
            *folders(
                _VSCODE,
                "CachedData",
                "CachedExtensionVSIXs",
                r"WebStorage\*\CacheStorage",
                r"Crashpad\reports",
            ),
            *web_cache(rf"{_VSCODE}\Partitions\*"),
            Location(rf"{_VSCODE}\logs", min_age_hours=LOG_MIN_AGE_HOURS),
        ),
        processes=("Code", "Code - Insiders"),
    ),
    Software(
        "category.app_tiktok_live",
        "TikTok LIVE Studio cache",
        (
            *web_cache(_TIKTOK),
            *folders(
                _TIKTOK,
                "DawnCache",
                "DawnGraphiteCache",
                "DawnWebGPUCache",
                "shader_cache",
                "gecko_cache",
                "logs",
            ),
        ),
        processes=("TikTok LIVE Studio",),
    ),
    Software(
        "category.app_hydra",
        "Hydra cache",
        web_cache(r"%APPDATA%\hydralauncher"),
        processes=("Hydra", "hydralauncher"),
    ),
    Software(
        "category.app_utorrent_web",
        "uTorrent Web cache",
        web_cache(r"%APPDATA%\uTorrent Web\utweb.exe.WebView2\EBWebView\Default"),
        processes=("utweb",),
    ),
    Software(
        "category.app_pgadmin",
        "pgAdmin cache",
        web_cache(r"%APPDATA%\pgadmin4"),
        processes=("pgAdmin4",),
    ),
    Software(
        "category.app_nvidia",
        "NVIDIA App cache",
        folders(rf"{_NVIDIA}\NVIDIA App\CefCache", *_NVIDIA_CACHES),
        processes=("NVIDIA app",),
    ),
    Software(
        "category.app_nvidia_overlay",
        "NVIDIA Overlay cache",
        folders(rf"{_NVIDIA}\NVIDIA Overlay\CefCache", *_NVIDIA_CACHES),
        processes=("NVIDIA Overlay",),
    ),
    Software(
        "category.app_cursor",
        "Cursor cache",
        web_cache(r"%APPDATA%\Cursor"),
        processes=("Cursor",),
    ),
    Software(
        "category.app_notion",
        "Notion cache",
        web_cache(r"%APPDATA%\Notion"),
        processes=("Notion",),
        uninstall_name="notion",
    ),
    Software(
        "category.app_obsidian",
        "Obsidian cache",
        web_cache(r"%APPDATA%\obsidian"),
        processes=("Obsidian",),
        uninstall_name="obsidian",
    ),
    Software(
        "category.app_figma",
        "Figma cache",
        web_cache(r"%APPDATA%\Figma"),
        processes=("Figma", "FigmaAgent"),
    ),
    Software(
        "category.app_postman",
        "Postman cache",
        (*web_cache(r"%APPDATA%\Postman"), *web_cache(r"%APPDATA%\Postman\Partitions\*")),
        processes=("Postman",),
        uninstall_name="postman",
    ),
    Software(
        "category.app_epic",
        "Epic Games Launcher cache",
        web_cache(r"%LOCALAPPDATA%\EpicGamesLauncher\Saved\webcache*"),
        processes=("EpicGamesLauncher", "EpicWebHelper"),
    ),
    Software(
        "category.app_steam",
        "Steam cache",
        (
            *web_cache(r"%LOCALAPPDATA%\Steam\htmlcache\*"),
            *folders(_STEAM, "depotcache", r"appcache\httpcache", r"steamapps\shadercache"),
            Location(rf"{_STEAM}\logs", min_age_hours=LOG_MIN_AGE_HOURS),
            Location(rf"{_STEAM}\dumps", min_age_hours=LOG_MIN_AGE_HOURS),
        ),
        processes=("steam", "steamwebhelper"),
    ),
    Software(
        "category.app_obs",
        "OBS Studio",
        tuple(
            Location(rf"%APPDATA%\obs-studio\{folder}", min_age_hours=LOG_MIN_AGE_HOURS)
            for folder in ("logs", "crashes", "profiler_data")
        ),
        processes=("obs64", "obs32"),
    ),
    Software(
        "category.app_vlc",
        "VLC",
        (Location(r"%APPDATA%\vlc\art"),),
        processes=("vlc",),
    ),
    Software(
        "category.app_minecraft",
        "Minecraft",
        tuple(
            Location(rf"%APPDATA%\.minecraft\{folder}", min_age_hours=LOG_MIN_AGE_HOURS)
            for folder in ("logs", "crash-reports")
        ),
        processes=("javaw", "Minecraft", "MinecraftLauncher"),
    ),
    # Só as cópias do TLauncher: os mundos em uso estão em `.minecraft\saves`
    Software(
        "category.app_minecraft_backups",
        "Minecraft backups (TLauncher)",
        folders(r"%APPDATA%\.minecraft\backup", "modpacks", "saves", "worlds"),
        processes=("javaw", "Minecraft", "MinecraftLauncher", "TLauncher"),
    ),
    Software(
        "category.app_teams",
        "Microsoft Teams cache",
        (
            *web_cache(r"%APPDATA%\Microsoft\Teams"),
            *web_cache(_NEW_TEAMS + r"\EBWebView\Default"),
        ),
        processes=("Teams", "ms-teams"),
    ),
    Software(
        "category.app_spotify",
        "Spotify cache",
        (
            Location(_SPOTIFY + r"\Data"),
            Location(_SPOTIFY_STORE + r"\Data"),
            *(
                location
                for root in (_SPOTIFY, _SPOTIFY_STORE)
                for profile in ("Browser", "Default")
                for location in web_cache(rf"{root}\{profile}")
            ),
            Location(_SPOTIFY_STORE + r"\component_crx_cache"),
        ),
        processes=("Spotify",),
        uninstall_name="spotify",
    ),
    Software(
        "category.app_telegram",
        "Telegram cache",
        folders(_TELEGRAM, "cache", "media_cache"),
        processes=("Telegram",),
    ),
    Software(
        "category.app_zoom",
        "Zoom logs",
        (Location(r"%APPDATA%\Zoom\logs"),),
        processes=("Zoom",),
    ),
    Software(
        "category.app_github_desktop",
        "GitHub Desktop cache",
        web_cache(r"%APPDATA%\GitHub Desktop"),
        processes=("GitHubDesktop",),
    ),
    Software(
        "category.app_adobe",
        "Adobe media cache",
        folders(r"%APPDATA%\Adobe\Common", "Media Cache Files", "Media Cache"),
        processes=(
            "Adobe Premiere Pro",
            "AfterFX",
            "aerender",
            "Adobe Media Encoder",
            "Audition",
        ),
    ),
    Software(
        "category.app_onedrive",
        "OneDrive logs",
        (Location(r"%LOCALAPPDATA%\Microsoft\OneDrive\logs"),),
        processes=("OneDrive",),
    ),
    # Do Maven ao Conan, repor custa trabalho ou descargas grandes: cada um na sua linha, para só
    # sair quando é escolhido. O Maven pode ter bibliotecas instaladas localmente, que não se voltam
    # a descarregar
    Software(
        "category.app_maven",
        "Maven repository",
        (Location(r"%USERPROFILE%\.m2\repository"),),
    ),
    # Cada modelo sai inteiro, com os atalhos que apontam para os seus ficheiros
    Software(
        "category.app_hugging_face",
        "Hugging Face models and datasets",
        tuple(
            Location(r"%USERPROFILE%\.cache\huggingface\hub", pattern=pattern, whole=True)
            for pattern in ("models--*", "datasets--*")
        ),
    ),
    Software(
        "category.app_pytorch",
        "PyTorch Hub models",
        (Location(r"%USERPROFILE%\.cache\torch\hub"),),
    ),
    # A base de dados está dentro da pasta `p`: sai tudo junto ou nada
    Software(
        "category.app_conan",
        "Conan package cache",
        (Location(r"%USERPROFILE%\.conan2", pattern="p", whole=True),),
        processes=("conan",),
    ),
    Software(
        "category.app_roblox",
        "Roblox logs and downloads",
        folders(r"%LOCALAPPDATA%\Roblox", "logs", "Downloads"),
        processes=("RobloxPlayerBeta", "RobloxStudioBeta"),
    ),
    Software(
        "category.app_playnite",
        "Playnite web cache",
        web_cache(r"%APPDATA%\Playnite\browsercache"),
        processes=("Playnite.DesktopApp", "Playnite.FullscreenApp", "CefSharp.BrowserSubprocess"),
    ),
    Software(
        "category.app_itch",
        "itch logs",
        (logs(r"%APPDATA%\itch\logs", "*"),),
        processes=("itch",),
    ),
    Software(
        "category.app_dolphin",
        "Dolphin shader cache",
        tuple(
            Location(rf"{root}\Dolphin Emulator\Cache\Shaders")
            for root in (r"%USERPROFILE%\Documents", "%APPDATA%")
        ),
        processes=("Dolphin",),
    ),
    Software(
        "category.app_pcsx2",
        "PCSX2 cache",
        (Location(r"%USERPROFILE%\Documents\PCSX2\cache"),),
        processes=("pcsx2", "pcsx2-qt", "pcsx2-qtx64"),
    ),
    Software(
        "category.app_godot",
        "Godot cache",
        (Location(r"%LOCALAPPDATA%\Godot"),),
        processes=("Godot",),
    ),
    # Só as pré-visualizações normais: as inteligentes servem para editar sem os originais
    Software(
        "category.app_lightroom",
        "Lightroom previews",
        (
            Location(
                r"%USERPROFILE%\Pictures\Lightroom",
                pattern="*Catalog Previews.lrdata",
                whole=True,
            ),
        ),
        processes=("Lightroom",),
    ),
    # As miniaturas e a base de dados que as indexa saem juntas
    Software(
        "category.app_kodi",
        "Kodi thumbnails",
        (
            Location(r"%APPDATA%\Kodi\userdata\Thumbnails"),
            Location(r"%APPDATA%\Kodi\userdata\Database", pattern="Textures*.db", files_only=True),
        ),
        processes=("kodi",),
    ),
    Software(
        "category.app_plex",
        "Plex image cache",
        (Location(r"%LOCALAPPDATA%\Plex Media Server\Cache\PhotoTranscoder"),),
        processes=("Plex Media Server",),
    ),
    Software(
        "category.app_stremio",
        "Stremio cache",
        (Location(r"%APPDATA%\stremio\stremio-server\stremio-cache"),),
        processes=("stremio", "stremio-runtime"),
    ),
    Software(
        "category.app_ea",
        "EA App",
        (
            Location(r"%LOCALAPPDATA%\EADesktop\cache"),
            *web_cache(r"%LOCALAPPDATA%\EADesktop\QtWebEngine\Default"),
            Location(r"%LOCALAPPDATA%\Electronic Arts\EA Desktop\Cache"),
            logs(r"%LOCALAPPDATA%\Electronic Arts\EA Desktop\Logs"),
        ),
        processes=("EADesktop", "EALaunchHelper", "EABackgroundService"),
        uninstall_name="ea app",
    ),
    Software(
        "category.app_battle_net",
        "Battle.net",
        (
            Location(r"%LOCALAPPDATA%\Battle.net\Cache"),
            *web_cache(r"%LOCALAPPDATA%\Battle.net\BrowserCaches\common"),
            Location(r"%LOCALAPPDATA%\Blizzard Entertainment\Battle.net\Cache"),
            logs(r"%LOCALAPPDATA%\Battle.net\Logs"),
        ),
        processes=("Battle.net", "Agent", "BlizzardBrowser"),
        uninstall_name="battle.net",
    ),
    Software(
        "category.app_gog",
        "GOG Galaxy",
        (
            logs(r"%PROGRAMDATA%\GOG.com\Galaxy\logs"),
            *web_cache(r"%LOCALAPPDATA%\GOG.com\Galaxy\webcache"),
        ),
        processes=("GalaxyClient", "GalaxyClientService", "GalaxyClient Helper"),
        uninstall_name="gog galaxy",
    ),
    Software(
        "category.app_riot",
        "Riot Client",
        (
            Location(
                r"%LOCALAPPDATA%\Riot Games\Riot Client\Logs", min_age_hours=LOG_MIN_AGE_HOURS
            ),
            *web_cache(r"%APPDATA%\riot-client-ux"),
        ),
        processes=("RiotClientServices", "RiotClientUx", "RiotClientUxRender"),
        uninstall_name="riot client",
    ),
    Software(
        "category.app_rockstar",
        "Rockstar Games Launcher",
        (
            logs(r"%USERPROFILE%\Documents\Rockstar Games\Launcher"),
            logs(r"%USERPROFILE%\Documents\Rockstar Games\Social Club"),
            *web_cache(r"%LOCALAPPDATA%\Rockstar Games\Launcher\webcache"),
        ),
        processes=("Launcher", "LauncherPatcher", "SocialClubHelper", "RockstarService"),
        uninstall_name="rockstar games launcher",
    ),
    Software(
        "category.app_resolve",
        "DaVinci Resolve",
        (
            logs(r"%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\logs"),
            logs(r"%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\logs"),
        ),
        processes=("Resolve", "Fusion", "fuscript"),
        uninstall_name="davinci resolve",
    ),
    Software(
        "category.app_capcut",
        "CapCut",
        (
            *web_cache(r"%LOCALAPPDATA%\CapCut\User Data"),
            logs(r"%LOCALAPPDATA%\CapCut\User Data\Logs"),
            Location(r"%LOCALAPPDATA%\CapCut\User Data\Cache\MotionBlurCache"),
        ),
        processes=("CapCut", "CapCut.exe", "CapCutRender", "CapCutHelper"),
        uninstall_name="capcut",
    ),
    Software(
        "category.app_after_effects",
        "After Effects",
        (Location(r"%LOCALAPPDATA%\Temp\Adobe\After Effects\*\Disk Cache - *.noindex"),),
        processes=("AfterFX", "aerender", "aerendercore", "Adobe Media Encoder"),
        uninstall_name="adobe after effects",
    ),
    Software(
        "category.app_blender",
        "Blender",
        (Location(r"%LOCALAPPDATA%\Blender Foundation\Blender\Cache"),),
        processes=("blender",),
        uninstall_name="blender",
    ),
    Software(
        "category.app_autodesk",
        "Autodesk",
        (logs(r"%LOCALAPPDATA%\Autodesk\ODIS\logs"),),
        processes=(
            "acad",
            "revit",
            "AdskAccess",
            "AdskAccessService",
            "AdskAccessCore",
            "AdskInstaller",
            "Installer",
            "setup",
        ),
        uninstall_name="autodesk",
    ),
    Software(
        "category.app_sketchup",
        "SketchUp",
        (
            *web_cache(r"%APPDATA%\SketchUp\SketchUp*\WebCache"),
            *web_cache(r"%LOCALAPPDATA%\SketchUp\SketchUp*\WebCache"),
            logs(r"%LOCALAPPDATA%\SketchUp\SketchUp*\SketchUp", "*log-sketchup.txt"),
        ),
        processes=("SketchUp", "LayOut", "Style Builder"),
        uninstall_name="sketchup",
    ),
    Software(
        "category.app_affinity",
        "Affinity",
        (
            *(logs(rf"%APPDATA%\Affinity\{app}\*", "Log.txt") for app in _AFFINITY_APPS),
            *(logs(rf"%APPDATA%\Affinity\{app}\*\CrashReports", "*.dmp") for app in _AFFINITY_APPS),
        ),
        processes=(
            "Designer",
            "Photo",
            "Publisher",
            "Affinity",
            "AffinityDesigner",
            "AffinityPhoto",
            "AffinityPublisher",
        ),
        uninstall_name="affinity",
    ),
    # A base de dados da cache não se pode apagar a meias, por isso não tem idade mínima
    Software(
        "category.app_google_earth",
        "Google Earth cache",
        (
            Location(
                r"%USERPROFILE%\AppData\LocalLow\Google\GoogleEarth\Cache",
                min_age_hours=0,
                keep=("pro_cookies.dat",),
            ),
        ),
        processes=("googleearth",),
    ),
    # Do Office só saem as caches: a pasta `Wef` também tem os suplementos instalados à mão
    Software(
        "category.app_office",
        "Office add-in cache",
        tuple(
            location
            for depth in (r"*", r"*\*", r"*\*\*")
            for location in web_cache(rf"{_OFFICE_WEBVIEW}\{depth}\EBWebView\Default")
        ),
        processes=("WINWORD", "EXCEL", "POWERPNT", "OUTLOOK", "ONENOTE", "MSACCESS"),
    ),
    Software(
        "category.app_clipchamp",
        "Clipchamp cache",
        web_cache(rf"{_CLIPCHAMP}\EBWebView\Default"),
        processes=("Clipchamp",),
    ),
    Software(
        "category.app_outlook",
        "New Outlook cache and logs",
        (
            *web_cache(r"%LOCALAPPDATA%\Microsoft\Olk\EBWebView\Default"),
            logs(r"%LOCALAPPDATA%\Microsoft\Olk\logs"),
        ),
        processes=("olk",),
    ),
    Software(
        "category.app_claude",
        "Claude cache and logs",
        (*web_cache(r"%LOCALAPPDATA%\Claude-Data\claude_*"), logs(r"%LOCALAPPDATA%\Claude\logs")),
        processes=("claude",),
    ),
    Software(
        "category.app_xrevive",
        "xrevive logs",
        (
            Location(
                r"%LOCALAPPDATA%\com.teraflopping.xrevive\logs", min_age_hours=LOG_MIN_AGE_HOURS
            ),
        ),
        processes=("xrevive",),
    ),
    Software(
        "category.app_mongodb_compass",
        "MongoDB Compass cache",
        web_cache(r"%APPDATA%\MongoDB Compass"),
        processes=("MongoDBCompass",),
    ),
)

LOCATIONS = locations_of(SOFTWARE)
