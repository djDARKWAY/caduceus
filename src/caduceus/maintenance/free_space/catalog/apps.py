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
_FIVEM = r"%LOCALAPPDATA%\FiveM\FiveM.app"
_WARGAMING = r"%PROGRAMDATA%\Wargaming.net\GameCenter"
_POWERTOYS = r"%LOCALAPPDATA%\Microsoft\PowerToys"
_POWERTOYS_LOW = r"%USERPROFILE%\AppData\LocalLow\Microsoft\PowerToys"
_ABLETON_EDITIONS = ("Suite", "Standard", "Intro", "Lite", "Trial", "Beta")
_FL_STUDIO_LOGS = r"%USERPROFILE%\Documents\Image-Line\FL Studio\Support\Logs"
_ITUNES_DATA = (
    r"%APPDATA%\Apple Computer\iTunes",
    r"%LOCALAPPDATA%\Packages\AppleInc.*\LocalCache\Roaming\Apple Computer\iTunes",
)


def _code_editor(profile: str) -> tuple[Location, ...]:
    """As caches e os registos do VS Code e dos editores feitos a partir dele."""
    return (
        *web_cache(profile),
        *folders(
            profile,
            "CachedData",
            "CachedExtensionVSIXs",
            r"WebStorage\*\CacheStorage",
            r"Crashpad\reports",
        ),
        *web_cache(rf"{profile}\Partitions\*"),
        Location(rf"{profile}\logs", min_age_hours=LOG_MIN_AGE_HOURS),
    )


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
        _code_editor(r"%APPDATA%\Code"),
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
        _code_editor(r"%APPDATA%\Cursor"),
        processes=("Cursor",),
    ),
    Software(
        "category.app_windsurf",
        "Windsurf cache",
        _code_editor(r"%APPDATA%\Windsurf"),
        processes=("Windsurf",),
    ),
    Software(
        "category.app_sublime_text",
        "Sublime Text cache",
        folders(r"%LOCALAPPDATA%\Sublime Text*", "Cache", "Index"),
        processes=("sublime_text",),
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
        folders(r"%APPDATA%\Adobe\Common", "Media Cache Files", "Media Cache", "Peak Files"),
        processes=(
            "Adobe Premiere Pro",
            "AfterFX",
            "aerender",
            "Adobe Media Encoder",
            "Audition",
        ),
    ),
    Software(
        "category.app_camera_raw",
        "Photoshop and Camera Raw cache",
        (Location(r"%LOCALAPPDATA%\Adobe\CameraRaw\Cache*"),),
        processes=("Photoshop", "Lightroom", "Adobe Bridge"),
    ),
    Software(
        "category.app_acrobat",
        "Adobe Acrobat cache",
        (
            Location(r"%USERPROFILE%\AppData\LocalLow\Adobe\Acrobat\DC\Acrobat\Cache"),
            Location(r"%LOCALAPPDATA%\Adobe\AcroCef\DC\Acrobat\Cache"),
        ),
        processes=("Acrobat", "AcroRd32", "AcroCEF", "RdrCEF"),
    ),
    # O Dropbox guarda aqui, durante três dias, o que se apagou: só sai o que já passou esse prazo
    Software(
        "category.app_dropbox",
        "Dropbox cache",
        tuple(
            Location(rf"%USERPROFILE%\{folder}\.dropbox.cache", min_age_hours=72)
            for folder in ("Dropbox", "* Dropbox")
        ),
        processes=("Dropbox",),
    ),
    # Sem processos: o MEGAsync está sempre aberto, e os registos com um dia já não são escritos
    Software(
        "category.app_mega",
        "MEGAsync logs",
        (logs(r"%LOCALAPPDATA%\Mega Limited\MEGAsync\logs", "*"),),
    ),
    Software(
        "category.app_docker_desktop",
        "Docker Desktop logs",
        (Location(r"%LOCALAPPDATA%\Docker\log", min_age_hours=LOG_MIN_AGE_HOURS),),
        processes=("Docker Desktop", "com.docker.backend"),
    ),
    Software(
        "category.app_webex",
        "Webex Meetings cache",
        (Location(r"%LOCALAPPDATA%\WebEx\wbxcache"),),
        processes=("CiscoCollabHost", "webexmta", "atmgr"),
    ),
    # Os torrents e o seu progresso estão ao lado, na `BT_backup`
    Software(
        "category.app_qbittorrent",
        "qBittorrent cache and logs",
        (
            Location(r"%LOCALAPPDATA%\qBittorrent\cache"),
            logs(r"%LOCALAPPDATA%\qBittorrent\logs", "*"),
        ),
        processes=("qbittorrent",),
    ),
    Software(
        "category.app_jdownloader",
        "JDownloader logs",
        (Location(r"%LOCALAPPDATA%\JDownloader 2*\logs", min_age_hours=LOG_MIN_AGE_HOURS),),
        processes=("JDownloader2", "javaw"),
    ),
    # Só o sistema do iPhone e do iPad já descarregado: as cópias de segurança estão noutra pasta
    Software(
        "category.app_itunes",
        "iPhone and iPad update files (iTunes)",
        tuple(
            Location(rf"{root}\* Software Updates", pattern="*.ipsw", files_only=True)
            for root in _ITUNES_DATA
        ),
        processes=("iTunes", "AppleDevices"),
    ),
    Software(
        "category.app_ableton",
        "Ableton Live cache",
        (
            Location(r"%APPDATA%\Ableton\Cache"),
            Location(r"%LOCALAPPDATA%\Ableton\Cache\cache\decoding"),
        ),
        processes=tuple(
            f"Ableton Live {version} {edition}"
            for version in range(9, 13)
            for edition in _ABLETON_EDITIONS
        ),
    ),
    Software(
        "category.app_krita",
        "Krita cache",
        (Location(r"%LOCALAPPDATA%\krita\cache"),),
        processes=("krita",),
    ),
    # O que o GIMP deixa em disco quando vai abaixo, que pode ter o tamanho das imagens abertas
    Software(
        "category.app_gimp",
        "GIMP swap files",
        (Location(r"%LOCALAPPDATA%\GIMP\*", pattern="gegl-swap-*", files_only=True),),
        processes=("gimp", "gimp-2.10", "gimp-3", "gimp-3.0", "gimp-3.2"),
    ),
    Software(
        "category.app_handbrake",
        "HandBrake logs",
        (logs(r"%APPDATA%\HandBrake\logs", "*"),),
        processes=("HandBrake", "HandBrake.Worker"),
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
    # A `transferable`, ao lado, junta os shaders de horas de jogo e não se volta a obter
    Software(
        "category.app_cemu",
        "Cemu shader cache",
        (Location(r"%APPDATA%\Cemu\shaderCache\precompiled"),),
        processes=("Cemu",),
    ),
    Software(
        "category.app_prism_launcher",
        "Prism Launcher cache",
        (Location(r"%APPDATA%\PrismLauncher\cache"),),
        processes=("prismlauncher",),
    ),
    Software(
        "category.app_amazon_games",
        "Amazon Games logs",
        tuple(
            Location(rf"%LOCALAPPDATA%\Amazon Games\Data\{folder}", min_age_hours=LOG_MIN_AGE_HOURS)
            for folder in ("Logs", "Dumps")
        ),
        processes=("Amazon Games", "Amazon Games UI", "Amazon Games Services"),
    ),
    # Só o que se volta a descarregar dos servidores: a `nui-storage` guarda as definições que cada
    # servidor grava, e a `game-storage` os ficheiros do jogo
    Software(
        "category.app_fivem",
        "FiveM server cache and logs",
        (
            Location(_FIVEM + r"\data\server-cache", min_age_hours=0, keep=("game",)),
            Location(_FIVEM + r"\data\server-cache-priv", min_age_hours=0),
            logs(_FIVEM + r"\logs"),
            Location(_FIVEM + r"\crashes", min_age_hours=LOG_MIN_AGE_HOURS),
        ),
        processes=("FiveM", "FiveM_GTAProcess", "FiveM_ChromeBrowser"),
    ),
    Software(
        "category.app_hoyoplay",
        "HoYoPlay cache",
        web_cache(r"%APPDATA%\Cognosphere\HYP\*\fedata"),
        processes=("HYP",),
    ),
    Software(
        "category.app_wargaming",
        "Wargaming Game Center",
        (Location(_WARGAMING + r"\cache"), logs(_WARGAMING + r"\logs", "*")),
        processes=("wgc",),
    ),
    # Só a `Render`: a `Temp`, noutra pasta, guarda cópias de segurança dos projetos
    Software(
        "category.app_filmora",
        "Filmora render files",
        (Location(r"%USERPROFILE%\Documents\Wondershare\Wondershare Filmora\Render"),),
        processes=("Wondershare Filmora", "Filmora"),
    ),
    # Na pasta temporária do Vegas há projetos por recuperar: só saem os registos
    Software(
        "category.app_vegas",
        "Vegas Pro logs",
        (
            logs(r"%LOCALAPPDATA%\VEGAS Pro\*"),
            logs(r"%LOCALAPPDATA%\Sony\Vegas Pro\*"),
        ),
    ),
    Software(
        "category.app_camtasia",
        "Camtasia logs",
        (
            logs(r"%APPDATA%\TechSmith\CamtasiaStudio\Logs", "*"),
            logs(r"%LOCALAPPDATA%\TechSmith\Logs", "*"),
        ),
        processes=("CamtasiaStudio", "Camtasia"),
    ),
    # Os instaladores apaga-os o próprio Native Access, e ficam numa pasta partilhada
    Software(
        "category.app_native_access",
        "Native Access cache and logs",
        (
            Location(r"%LOCALAPPDATA%\Native Instruments\Native Access*\Cache"),
            Location(r"%LOCALAPPDATA%\Cache\Native Instruments\Native Access\Cache"),
            logs(r"%LOCALAPPDATA%\Cache\Native Instruments\Native Access"),
        ),
        processes=("Native Access",),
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
        (
            *web_cache(rf"{_CLIPCHAMP}\EBWebView\Default"),
            *folders(
                rf"{_CLIPCHAMP}\EBWebView",
                "GrShaderCache",
                "ShaderCache",
                "GPUPersistentCache",
                "component_crx_cache",
            ),
        ),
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
    # Ao lado da `cache` e do `log` estão a biblioteca, as definições e as cópias de segurança
    Software(
        "category.app_jellyfin",
        "Jellyfin cache and logs",
        tuple(
            location
            for root in (r"%PROGRAMDATA%\Jellyfin\Server", r"%LOCALAPPDATA%\jellyfin")
            for location in (
                Location(rf"{root}\cache", keep=(".jellyfin-cache", "CACHEDIR.TAG")),
                logs(rf"{root}\log"),
            )
        ),
        processes=("jellyfin", "Jellyfin.Windows.Tray"),
    ),
    Software(
        "category.app_emby",
        "Emby Server cache and logs",
        (
            Location(r"%APPDATA%\Emby-Server\programdata\cache"),
            logs(r"%APPDATA%\Emby-Server\programdata\logs", "*.txt"),
        ),
        processes=("EmbyServer", "EmbyTray"),
    ),
    # Só os livros convertidos para leitura: na raiz da `calibre-cache` estão também as posições de
    # leitura do servidor e o estado do editor
    Software(
        "category.app_calibre",
        "calibre book cache",
        tuple(
            Location(r"%LOCALAPPDATA%\calibre-cache", pattern=name, whole=True)
            for name in ("ev2", "srvb")
        ),
        processes=("calibre", "calibre-parallel", "calibre-server", "ebook-viewer", "ebook-edit"),
    ),
    # Nunca a `Cache`: é a única cópia das etiquetas e classificações dos ficheiros sem XMP
    Software(
        "category.app_bridge",
        "Adobe Bridge logs",
        (
            logs(r"%APPDATA%\Adobe\Bridge*"),
            logs(r"%APPDATA%\Adobe\Bridge*\Logs"),
        ),
        processes=("Adobe Bridge",),
    ),
    Software(
        "category.app_substance_painter",
        "Substance 3D Painter logs",
        (
            logs(r"%LOCALAPPDATA%\Adobe\Adobe Substance 3D Painter", "log.txt"),
            logs(r"%LOCALAPPDATA%\Allegorithmic\Substance Painter", "log.txt"),
        ),
        processes=("Adobe Substance 3D Painter", "Substance Painter"),
    ),
    # A `Download`, ao lado, guarda as capas da loja, que não vêm nos ficheiros de música
    Software(
        "category.app_itunes_artwork",
        "iTunes artwork cache",
        (Location(r"%USERPROFILE%\Music\iTunes\Album Artwork\Cache"),),
        processes=("iTunes",),
    ),
    # Só as miniaturas: ao lado há máscaras, sequências e proxies de que os projetos precisam
    Software(
        "category.app_kdenlive",
        "Kdenlive thumbnails",
        folders(r"%LOCALAPPDATA%\kdenlive\cache\*", "audiothumbs", "videothumbs"),
        processes=("kdenlive",),
    ),
    # Do Stream Deck ao Nextcloud, sem processos: estão sempre abertos, e os registos com um dia já
    # não são escritos
    Software(
        "category.app_stream_deck",
        "Elgato Stream Deck logs",
        (logs(r"%APPDATA%\Elgato\StreamDeck\logs"),),
    ),
    Software(
        "category.app_sharex",
        "ShareX logs",
        (logs(r"%USERPROFILE%\Documents\ShareX\Logs", "ShareX-Log-*.txt"),),
    ),
    Software(
        "category.app_powertoys",
        "PowerToys logs",
        (
            logs(rf"{_POWERTOYS}\Logs\*"),
            logs(rf"{_POWERTOYS}\*\Logs"),
            logs(rf"{_POWERTOYS}\*\Logs\*"),
            logs(rf"{_POWERTOYS}\PowerToys Run\Logs\*", "*.txt"),
            logs(rf"{_POWERTOYS_LOW}\logs\*"),
            logs(rf"{_POWERTOYS_LOW}\logs\*\*"),
        ),
    ),
    Software(
        "category.app_icue",
        "Corsair iCUE logs",
        (
            logs(r"%LOCALAPPDATA%\Corsair\CUE\logs"),
            logs(r"%PROGRAMDATA%\Corsair\CUE\Service logs", "Service_Trace*.log"),
        ),
    ),
    Software(
        "category.app_steelseries",
        "SteelSeries Engine logs",
        (logs(r"%PROGRAMDATA%\SteelSeries\SteelSeries Engine*\Logs", "*.log*"),),
    ),
    # O `permanent_delete.log`, ao lado, diz que ficheiros a sincronização apagou de vez
    Software(
        "category.app_nextcloud",
        "Nextcloud logs",
        (logs(r"%APPDATA%\Nextcloud\logs", "*_nextcloud.log*"),),
    ),
    # A `user\backup` guarda cópias dos documentos, e a `uno_packages` as extensões instaladas
    Software(
        "category.app_libreoffice",
        "LibreOffice logs and crash dumps",
        (
            logs(r"%APPDATA%\LibreOffice\*\cache"),
            logs(r"%APPDATA%\LibreOffice\*\crash", "*.dmp"),
        ),
        processes=("soffice", "soffice.bin"),
    ),
    Software(
        "category.app_sumatra",
        "SumatraPDF thumbnails",
        (Location(r"%LOCALAPPDATA%\SumatraPDF\sumatrapdfcache", pattern="*.png", files_only=True),),
        processes=("SumatraPDF",),
    ),
    Software(
        "category.app_virtualbox",
        "VirtualBox logs",
        (
            logs(r"%USERPROFILE%\.VirtualBox", "*.log*"),
            logs(r"%USERPROFILE%\VirtualBox VMs\*\Logs", "VBox*.log*"),
            logs(r"%USERPROFILE%\VirtualBox VMs\*\*\Logs", "VBox*.log*"),
        ),
        processes=("VirtualBox", "VirtualBoxVM", "VBoxHeadless", "VBoxSVC"),
    ),
    Software(
        "category.app_tlauncher",
        "TLauncher cache and logs",
        (
            Location(r"%APPDATA%\.tlauncher\cache"),
            Location(r"%APPDATA%\.tlauncher\logs", min_age_hours=LOG_MIN_AGE_HOURS),
        ),
        processes=("javaw", "TLauncher"),
    ),
    # A `achievements.db` guarda conquistas fixadas e desbloqueios que só existem ali
    Software(
        "category.app_duckstation",
        "DuckStation cache",
        tuple(
            Location(rf"{root}\DuckStation\cache", keep=("achievements.db",))
            for root in ("%LOCALAPPDATA%", r"%USERPROFILE%\Documents")
        ),
        processes=("duckstation-qt-x64-ReleaseLTCG", "duckstation-qt-ARM64-ReleaseLTCG"),
    ),
    Software(
        "category.app_ppsspp",
        "PPSSPP cache",
        (Location(r"%USERPROFILE%\Documents\PPSSPP\PSP\SYSTEM\CACHE"),),
        processes=("PPSSPPWindows64", "PPSSPPWindows"),
    ),
    # A `cache\shader`, ao lado, junta os shaders de horas de jogo, como no Cemu
    Software(
        "category.app_ryujinx",
        "Ryujinx CPU cache and logs",
        (
            Location(r"%APPDATA%\Ryujinx\games\*\cache\cpu"),
            logs(r"%APPDATA%\Ryujinx\Logs", "*"),
        ),
        processes=("Ryujinx",),
    ),
    # As cópias automáticas do Inkscape não estão aqui: ver a `INetCache` nas caches do sistema
    Software(
        "category.app_inkscape",
        "Inkscape logs",
        (logs(r"%APPDATA%\inkscape"),),
        processes=("inkscape",),
    ),
    # A cache do FreeCAD guarda a recuperação de documentos: só saem registos e relatórios de falhas
    Software(
        "category.app_freecad",
        "FreeCAD logs and crash reports",
        tuple(
            location
            for root in (r"%APPDATA%\FreeCAD", r"%APPDATA%\FreeCAD\v*")
            for location in (logs(root, "FreeCAD*.log"), logs(rf"{root}\CrashReports", "*"))
        ),
        processes=("FreeCAD", "FreeCADCmd"),
    ),
    Software(
        "category.app_unity_hub",
        "Unity Hub logs",
        (logs(r"%APPDATA%\UnityHub\logs", "*"),),
        processes=("Unity Hub",),
    ),
    # O Cinema 4D grava na `_BugReports` as cenas que recupera depois de uma falha
    Software(
        "category.app_cinema4d",
        "Cinema 4D bug reports",
        tuple(
            logs(r"%APPDATA%\Maxon\*\_BugReports", pattern)
            for pattern in ("*.dmp", "_BugReport*.txt")
        ),
        processes=("Cinema 4D",),
    ),
    Software(
        "category.app_shotcut",
        "Shotcut thumbnails and logs",
        (
            Location(r"%LOCALAPPDATA%\Meltytech\Shotcut\thumbnails"),
            logs(r"%LOCALAPPDATA%\Meltytech\Shotcut", "shotcut-log.*"),
        ),
        processes=("shotcut",),
    ),
    Software(
        "category.app_fl_studio",
        "FL Studio logs",
        (
            logs(_FL_STUDIO_LOGS),
            logs(_FL_STUDIO_LOGS + r"\Startup"),
            logs(_FL_STUDIO_LOGS + r"\Notifications"),
            logs(_FL_STUDIO_LOGS + r"\Crash", "*"),
        ),
        processes=("FL", "FL64"),
    ),
    Software(
        "category.app_modrinth",
        "Modrinth App logs",
        (
            logs(r"%APPDATA%\ModrinthApp\launcher_logs", "*"),
            logs(r"%APPDATA%\ModrinthApp\profiles\*\logs", "*"),
            logs(r"%APPDATA%\ModrinthApp\profiles\*\crash-reports", "*"),
        ),
        processes=("Modrinth App", "javaw"),
    ),
    Software(
        "category.app_curseforge",
        "CurseForge logs",
        (
            logs(r"%APPDATA%\CurseForge\Logs", "*"),
            logs(r"%APPDATA%\CurseForge\agent\logs", "*"),
            logs(r"%USERPROFILE%\curseforge\minecraft\Instances\*\logs", "*"),
            logs(r"%USERPROFILE%\curseforge\minecraft\Instances\*\crash-reports", "*"),
        ),
        processes=("CurseForge", "javaw"),
    ),
    Software(
        "category.app_lunar_client",
        "Lunar Client logs",
        tuple(
            logs(rf"%USERPROFILE%\.lunarclient\{folder}", "*.log*")
            for folder in ("logs", r"logs\*", r"offline\*\logs")
        ),
        processes=("Lunar Client", "javaw"),
    ),
    Software(
        "category.app_geforce_now",
        "GeForce NOW logs",
        (logs(r"%LOCALAPPDATA%\NVIDIA Corporation\GeForceNOW", "*.log*"),),
        processes=("GeForceNOW",),
    ),
    # Os discos virtuais (`Engine`), com as aplicações e os jogos instalados, ficam de fora
    Software(
        "category.app_bluestacks",
        "BlueStacks logs",
        (logs(r"%PROGRAMDATA%\BlueStacks_nxt\Logs", "*.log*"),),
        processes=("HD-Player",),
    ),
)

LOCATIONS = locations_of(SOFTWARE)
