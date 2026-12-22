"""
Limpar as caches das aplicações

Apaga as caches de aplicações conhecidas: Discord, Slack, Microsoft Teams, Telegram, Signal,
Spotify, Zoom (neste, os registos), TikTok LIVE Studio, Hydra, uTorrent Web, pgAdmin, a NVIDIA App,
Google Earth, Office (suplementos), Clipchamp, o novo Outlook, Claude, xrevive, MongoDB Compass,
Notion, Obsidian, Figma, Postman, VS Code (incluindo as extensões descarregadas), Cursor, GitHub
Desktop, OBS Studio, VLC, Minecraft (e, numa linha à parte, as cópias de segurança de mundos e
modpacks que o TLauncher faz, que não se voltam a gerar), a loja, as transferências (`depotcache`),
os shaders e os registos do Steam, o Epic Games Launcher, o Ubisoft Connect, o Adobe (a cache de
multimédia), o OneDrive e o Google Drive (só os registos), e os instaladores que as aplicações
descarregam para se atualizarem (Squirrel e electron-updater). Limita-se às caches e registos
conhecidos. Limpa ainda o Roblox, o Playnite, o itch, o Dolphin, o PCSX2, o Godot, as
pré-visualizações do Lightroom, o Kodi, o Plex, o Stremio e, cada um na sua linha, o que é caro
de repor: Maven, Hugging Face, PyTorch e Conan.
As aplicações abertas são preservadas, sem terminar processos.
"""

from dataclasses import replace

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.free_space.cleaner import (
    Location,
    chromium_caches,
)
from caduceus.maintenance.free_space.extended_caches import APP_LOCATIONS

_VSCODE = "category.app_vscode"
_STEAM = "category.app_steam"
_MINECRAFT_BACKUPS = "category.app_minecraft_backups"
_NEW_TEAMS = r"%LOCALAPPDATA%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams"
_SPOTIFY_STORE = r"%LOCALAPPDATA%\Packages\SpotifyAB.SpotifyMusic_zpdnekdrzrea0\LocalCache\Spotify"
_TELEGRAM = r"%APPDATA%\Telegram Desktop\tdata\user_data"
_UPDATES = "category.app_update_leftovers"
_TIKTOK = r"%APPDATA%\TikTok LIVE Studio"
_TIKTOK_CACHES = (
    "Cache",
    "Code Cache",
    "GPUCache",
    "DawnCache",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
    "shader_cache",
    "gecko_cache",
    "logs",
)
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
# Do electron-updater só sai o que ele descarregou: a pasta pode ter mais coisas da aplicação
UPDATE_LEFTOVERS = (
    Location(r"%LOCALAPPDATA%\SquirrelTemp", _UPDATES, min_age_hours=24),
    Location(r"%LOCALAPPDATA%\*-updater\pending", _UPDATES),
    Location(r"%LOCALAPPDATA%\*-updater", _UPDATES, pattern="installer.exe", files_only=True),
    Location(r"%LOCALAPPDATA%\*-updater", _UPDATES, pattern="package.7z", files_only=True),
)
_LEGACY_LOCATIONS = (
    *UPDATE_LEFTOVERS,
    *chromium_caches(r"%APPDATA%\discord", "category.app_discord"),
    Location(r"%APPDATA%\discord\logs", "category.app_discord"),
    Location(r"%LOCALAPPDATA%\Discord\phoenix\logs", "category.app_discord"),
    *chromium_caches(r"%APPDATA%\Slack", "category.app_slack"),
    *chromium_caches(r"%APPDATA%\Signal", "category.app_signal"),
    Location(r"%LOCALAPPDATA%\Google\DriveFS\Logs", "category.app_google_drive"),
    Location(r"%LOCALAPPDATA%\Ubisoft Game Launcher\cache", "category.app_ubisoft"),
    *chromium_caches(r"%APPDATA%\Code", _VSCODE),
    Location(r"%APPDATA%\Code\CachedData", _VSCODE),
    Location(r"%APPDATA%\Code\CachedExtensionVSIXs", _VSCODE),
    Location(r"%APPDATA%\Code\WebStorage\*\CacheStorage", _VSCODE),
    Location(r"%APPDATA%\Code\Crashpad\reports", _VSCODE),
    *chromium_caches(r"%APPDATA%\Code\Partitions\*", _VSCODE),
    *(Location(rf"{_TIKTOK}\{name}", "category.app_tiktok_live") for name in _TIKTOK_CACHES),
    *chromium_caches(r"%APPDATA%\hydralauncher", "category.app_hydra"),
    *chromium_caches(
        r"%APPDATA%\uTorrent Web\utweb.exe.WebView2\EBWebView\Default", "category.app_utorrent_web"
    ),
    *chromium_caches(r"%APPDATA%\pgadmin4", "category.app_pgadmin"),
    *(
        Location(rf"%LOCALAPPDATA%\NVIDIA Corporation\{app}\CefCache\{name}", label)
        for app, label in (
            ("NVIDIA App", "category.app_nvidia"),
            ("NVIDIA Overlay", "category.app_nvidia_overlay"),
        )
        for name in _NVIDIA_CACHES
    ),
    *chromium_caches(r"%APPDATA%\Cursor", "category.app_cursor"),
    *chromium_caches(r"%APPDATA%\Notion", "category.app_notion"),
    *chromium_caches(r"%APPDATA%\obsidian", "category.app_obsidian"),
    *chromium_caches(r"%APPDATA%\Figma", "category.app_figma"),
    *chromium_caches(r"%APPDATA%\Postman", "category.app_postman"),
    *chromium_caches(r"%APPDATA%\Postman\Partitions\*", "category.app_postman"),
    *chromium_caches(r"%LOCALAPPDATA%\EpicGamesLauncher\Saved\webcache*", "category.app_epic"),
    *chromium_caches(r"%LOCALAPPDATA%\Steam\htmlcache\*", _STEAM),
    Location(r"%PROGRAMFILES(X86)%\Steam\depotcache", _STEAM),
    Location(r"%PROGRAMFILES(X86)%\Steam\appcache\httpcache", _STEAM),
    Location(r"%PROGRAMFILES(X86)%\Steam\steamapps\shadercache", _STEAM),
    Location(r"%PROGRAMFILES(X86)%\Steam\logs", _STEAM, min_age_hours=LOG_MIN_AGE_HOURS),
    Location(r"%PROGRAMFILES(X86)%\Steam\dumps", _STEAM, min_age_hours=LOG_MIN_AGE_HOURS),
    Location(r"%APPDATA%\Code\logs", _VSCODE, min_age_hours=LOG_MIN_AGE_HOURS),
    *(
        Location(
            rf"%APPDATA%\obs-studio\{folder}", "category.app_obs", min_age_hours=LOG_MIN_AGE_HOURS
        )
        for folder in ("logs", "crashes", "profiler_data")
    ),
    Location(r"%APPDATA%\vlc\art", "category.app_vlc"),
    *(
        Location(
            rf"%APPDATA%\.minecraft\{folder}",
            "category.app_minecraft",
            min_age_hours=LOG_MIN_AGE_HOURS,
        )
        for folder in ("logs", "crash-reports")
    ),
    # Só as cópias do TLauncher: os mundos em uso estão em `.minecraft\saves`
    *(
        Location(rf"%APPDATA%\.minecraft\backup\{folder}", _MINECRAFT_BACKUPS)
        for folder in ("modpacks", "saves", "worlds")
    ),
    *chromium_caches(r"%APPDATA%\Microsoft\Teams", "category.app_teams"),
    *chromium_caches(_NEW_TEAMS + r"\EBWebView\Default", "category.app_teams"),
    Location(r"%LOCALAPPDATA%\Spotify\Data", "category.app_spotify"),
    Location(_SPOTIFY_STORE + r"\Data", "category.app_spotify"),
    *(
        location
        for root in (r"%LOCALAPPDATA%\Spotify", _SPOTIFY_STORE)
        for profile in ("Browser", "Default")
        for location in chromium_caches(rf"{root}\{profile}", "category.app_spotify")
    ),
    Location(_SPOTIFY_STORE + r"\component_crx_cache", "category.app_spotify"),
    Location(_TELEGRAM + r"\cache", "category.app_telegram"),
    Location(_TELEGRAM + r"\media_cache", "category.app_telegram"),
    Location(r"%APPDATA%\Zoom\logs", "category.app_zoom"),
    *chromium_caches(r"%APPDATA%\GitHub Desktop", "category.app_github_desktop"),
    Location(r"%APPDATA%\Adobe\Common\Media Cache Files", "category.app_adobe"),
    Location(r"%APPDATA%\Adobe\Common\Media Cache", "category.app_adobe"),
    Location(r"%LOCALAPPDATA%\Microsoft\OneDrive\logs", "category.app_onedrive"),
)


_PROCESSES = {
    "category.app_discord": ("Discord", "DiscordCanary", "DiscordPTB"),
    "category.app_tiktok_live": ("TikTok LIVE Studio",),
    "category.app_hydra": ("Hydra", "hydralauncher"),
    "category.app_utorrent_web": ("utweb",),
    "category.app_pgadmin": ("pgAdmin4",),
    "category.app_nvidia": ("NVIDIA app",),
    "category.app_nvidia_overlay": ("NVIDIA Overlay",),
    "category.app_slack": ("slack",),
    "category.app_signal": ("Signal",),
    "category.app_google_drive": ("GoogleDriveFS",),
    "category.app_ubisoft": ("upc", "UbisoftConnect", "UplayWebCore"),
    _VSCODE: ("Code", "Code - Insiders"),
    "category.app_cursor": ("Cursor",),
    "category.app_notion": ("Notion",),
    "category.app_obsidian": ("Obsidian",),
    "category.app_figma": ("Figma", "FigmaAgent"),
    "category.app_postman": ("Postman",),
    "category.app_epic": ("EpicGamesLauncher", "EpicWebHelper"),
    _STEAM: ("steam", "steamwebhelper"),
    "category.app_obs": ("obs64", "obs32"),
    "category.app_vlc": ("vlc",),
    "category.app_minecraft": ("javaw", "Minecraft", "MinecraftLauncher"),
    _MINECRAFT_BACKUPS: ("javaw", "Minecraft", "MinecraftLauncher", "TLauncher"),
    "category.app_teams": ("Teams", "ms-teams"),
    "category.app_spotify": ("Spotify",),
    "category.app_telegram": ("Telegram",),
    "category.app_zoom": ("Zoom",),
    "category.app_github_desktop": ("GitHubDesktop",),
    "category.app_adobe": (
        "Adobe Premiere Pro",
        "AfterFX",
        "aerender",
        "Adobe Media Encoder",
        "Audition",
    ),
    "category.app_onedrive": ("OneDrive",),
    _UPDATES: ("Update", "Squirrel", "msiexec", "installer", "setup"),
}
LOCATIONS = (
    tuple(
        replace(location, processes=_PROCESSES[location.label_key])
        for location in _LEGACY_LOCATIONS
    )
    + APP_LOCATIONS
)
