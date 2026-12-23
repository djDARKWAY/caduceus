"""
Limpar as caches do sistema

Apaga as transferências do Windows Update e da Otimização da Entrega, os relatórios de erros
antigos e as caches do Windows e de shaders. Limpa ainda os restos de instaladores de drivers
da NVIDIA e da AMD e as atualizações descarregadas pela NVIDIA App e pelo Logitech G HUB. Apaga
os registos antigos do ASUS Armoury Crate e do Razer Synapse. Apaga também os registos e a cache de
análises do Windows Defender (sem tocar na quarentena), a cache de tipos de letra do Windows e as
miniaturas do Explorador. Nunca toca nos anexos abertos pelo Outlook.
O Windows, o Defender e os jogos voltam a criar as caches quando precisam.
"""

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.free_space.cleaner import Location

_PACKAGES = r"%LOCALAPPDATA%\Packages"
_DRIVERS = "category.driver_installers"
_DEFENDER = r"%PROGRAMDATA%\Microsoft\Windows Defender"
LOCATIONS = (
    Location(
        r"%WINDIR%\SoftwareDistribution\Download",
        "category.windows_update_cache",
        needs_admin=True,
    ),
    Location(
        r"%WINDIR%\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows"
        r"\DeliveryOptimization\Cache",
        "category.delivery_optimization_cache",
        needs_admin=True,
    ),
    *(
        Location(
            rf"{root}\Microsoft\Windows\WER\{folder}",
            "category.error_reports",
            min_age_hours=LOG_MIN_AGE_HOURS,
            needs_admin=root == "%PROGRAMDATA%",
        )
        for root in ("%LOCALAPPDATA%", "%PROGRAMDATA%")
        for folder in ("ReportArchive", "ReportQueue", "Temp")
    ),
    Location(r"%LOCALAPPDATA%\D3DSCache", "category.directx_shader_cache"),
    Location(r"%LOCALAPPDATA%\NVIDIA\DXCache", "category.nvidia_shader_cache"),
    Location(r"%LOCALAPPDATA%\NVIDIA\GLCache", "category.nvidia_shader_cache"),
    *(
        Location(rf"%USERPROFILE%\AppData\LocalLow\NVIDIA\{folder}", "category.nvidia_shader_cache")
        for folder in ("DXCache", r"PerDriverVersion\DXCache")
    ),
    Location(r"%LOCALAPPDATA%\AMD\DxCache", "category.amd_shader_cache"),
    Location(r"%LOCALAPPDATA%\AMD\GLCache", "category.amd_shader_cache"),
    *(
        Location(rf"%LOCALAPPDATA%\AMD\{folder}", "category.amd_shader_cache")
        for folder in ("DxcCache", "OglCache", "VkCache")
    ),
    Location(r"%LOCALAPPDATA%\NVIDIA\OptixCache", "category.nvidia_shader_cache"),
    Location(r"%APPDATA%\NVIDIA\ComputeCache", "category.nvidia_shader_cache"),
    Location(r"%USERPROFILE%\AppData\LocalLow\Intel\ShaderCache", "category.intel_shader_cache"),
    Location(r"%USERPROFILE%\AppData\LocalLow\Sun\Java\Deployment\cache", "category.java_cache"),
    Location(
        _PACKAGES + r"\Microsoft.WindowsStore_8wekyb3d8bbwe\LocalCache", "category.store_cache"
    ),
    Location(
        _PACKAGES + r"\Microsoft.Windows.Search_cw5n1h2txyewy\AC\INetCache",
        "category.search_cache",
    ),
    # O Outlook abre os anexos em `Content.Outlook`, e o que o utilizador edita e guarda fica lá.
    # Em `inkscape` estão as cópias automáticas do Inkscape (a pasta de cache do utilizador da GLib)
    Location(
        r"%LOCALAPPDATA%\Microsoft\Windows\INetCache",
        "category.internet_cache",
        keep=("Content.Outlook", "inkscape"),
    ),
    Location(r"%SYSTEMDRIVE%\NVIDIA", _DRIVERS, needs_admin=True),
    Location(r"%SYSTEMDRIVE%\AMD", _DRIVERS, needs_admin=True),
    Location(
        r"%PROGRAMDATA%\NVIDIA Corporation\Downloader",
        _DRIVERS,
        needs_admin=True,
    ),
    Location(
        r"%PROGRAMDATA%\NVIDIA Corporation\NVIDIA App\UpdateFramework\ota-artifacts",
        _DRIVERS,
        min_age_hours=LOG_MIN_AGE_HOURS,
        needs_admin=True,
        processes=("NVIDIA app",),
    ),
    # Só a `cache`: a pasta `depots`, ao lado, é a versão instalada do G HUB
    Location(
        r"%PROGRAMDATA%\LGHUB\cache",
        _DRIVERS,
        min_age_hours=LOG_MIN_AGE_HOURS,
        needs_admin=True,
    ),
    # Há uma pasta por componente, e só saem os registos (`.log`, `.log.1`, `.log.bak`)
    Location(
        r"%PROGRAMDATA%\ASUS\ARMOURY CRATE Diagnosis\*",
        "category.asus_logs",
        pattern="*.log*",
        min_age_hours=LOG_MIN_AGE_HOURS,
        needs_admin=True,
        files_only=True,
    ),
    *(
        Location(
            rf"%PROGRAMDATA%\Razer\{folder}",
            "category.razer_logs",
            pattern="*.log*",
            min_age_hours=LOG_MIN_AGE_HOURS,
            needs_admin=True,
            files_only=True,
        )
        for folder in (r"*\Log*", r"Synapse3\Service\Log")
    ),
    Location(_DEFENDER + r"\Support", "category.defender_cache", needs_admin=True),
    Location(
        _DEFENDER + r"\Scans\History\CacheManager", "category.defender_cache", needs_admin=True
    ),
    # O Windows reconstrói a cache de tipos de letra, e o que o serviço tem em uso fica de fora
    Location(
        r"%WINDIR%\ServiceProfiles\LocalService\AppData\Local\FontCache",
        "category.font_cache",
        needs_admin=True,
    ),
    # O índice e as miniaturas saem juntos, por isso não há idade mínima
    Location(
        r"%LOCALAPPDATA%\Microsoft\Windows\Explorer",
        "category.thumbnail_cache",
        pattern="thumbcache_*.db",
        min_age_hours=0,
        files_only=True,
    ),
)
