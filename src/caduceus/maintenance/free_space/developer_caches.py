r"""
Limpar as caches de programação

Apaga as caches de pacotes do npm, do pnpm, do Yarn, do Bun, do pip, do uv, do Poetry, do
Composer, do pre-commit, do NuGet, do Gradle, do Cargo, do Go e do Dart, os navegadores e binários
descarregados pelo Playwright, pelo Cypress, pelo Puppeteer, pelo Electron e pelo node-gyp, a
cache de pacotes do Unity, a Derived Data Cache do Unreal Engine, as versões do Gradle, os
runtimes do Codex, os binários do MongoDB, a cache do Android Studio, a cache de componentes do
Visual Studio as caches dos IDE da JetBrains (que se reconstroem com uma nova indexação) e as
versões antigas das extensões do VS Code. Apaga ainda a base de dados do IntelliSense do C/C++, a
cache do DotSlash, os arquivos dos JDK descarregados pelo Gradle, os registos dos seus processos
em segundo plano, as caches do SonarQube, do Expo, do SDK do Android, do Prisma, do Corepack, do
Deno, do electron-builder, do TypeScript e do analisador do Dart, as caches do sbt/Ivy, do
Coursier, do vcpkg e do NetBeans, os pacotes já descarregados e o índice do Conda (os ambientes
ficam), e os registos e temporários dos
IDE da JetBrains e do Android Studio. Poupa os ambientes virtuais do Poetry, que
vivem dentro da cache, e não mexe na do Dart enquanto houver ferramentas instaladas globalmente,
que dependem dela. Os pacotes voltam a ser descarregados na próxima compilação ou instalação (sem
rede, essa falha). Não mexe nos projetos, nos `node_modules` nem na pasta `.nuget\packages`. O que
não está instalado é ignorado.
"""

import os
from pathlib import Path

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.actions import Outcome, Report
from caduceus.maintenance.free_space.cleaner import (
    Location,
    clean_locations,
    estimate_locations,
    folder_size,
    preview_locations,
)
from caduceus.maintenance.free_space.vscode_extensions import (
    clean_old_extensions,
    estimate_old_extensions,
    old_versions,
)

LOCATIONS = (
    Location(r"%LOCALAPPDATA%\npm-cache", "category.npm_cache"),
    Location(r"%LOCALAPPDATA%\pnpm\store", "category.pnpm_cache"),
    Location(r"%LOCALAPPDATA%\pnpm-cache", "category.pnpm_cache"),
    Location(r"%LOCALAPPDATA%\Yarn\Cache", "category.yarn_cache"),
    Location(r"%LOCALAPPDATA%\Yarn\Berry\cache", "category.yarn_cache"),
    Location(r"%USERPROFILE%\.bun\install\cache", "category.bun_cache"),
    Location(r"%LOCALAPPDATA%\Composer\files", "category.composer_cache"),
    Location(r"%LOCALAPPDATA%\Composer\repo", "category.composer_cache"),
    Location(r"%LOCALAPPDATA%\pip\Cache", "category.pip_cache"),
    Location(r"%LOCALAPPDATA%\NuGet\v3-cache", "category.nuget_cache"),
    Location(r"%LOCALAPPDATA%\NuGet\plugins-cache", "category.nuget_cache"),
    Location(r"%USERPROFILE%\.gradle\caches", "category.gradle_cache"),
    # Uma distribuição apagada a meio fica estragada: só com o Gradle e o Android Studio fechados
    Location(
        r"%USERPROFILE%\.gradle\wrapper\dists",
        "category.gradle_wrapper",
        pattern="gradle-*",
        processes=("java", "javaw", "studio64"),
    ),
    Location(
        r"%LOCALAPPDATA%\Google\AndroidStudio*\caches",
        "category.android_studio_cache",
        processes=("studio64",),
    ),
    Location(
        r"%USERPROFILE%\.cache\codex-runtimes", "category.codex_runtimes", processes=("codex",)
    ),
    Location(
        r"%USERPROFILE%\.cache\mongodb-binaries",
        "category.mongodb_binaries",
        processes=("mongod",),
    ),
    Location(r"%USERPROFILE%\.cargo\registry\cache", "category.cargo_cache"),
    Location(r"%USERPROFILE%\.cargo\registry\src", "category.cargo_cache"),
    Location(r"%LOCALAPPDATA%\uv\cache", "category.uv_cache"),
    Location(r"%LOCALAPPDATA%\pypoetry\Cache", "category.poetry_cache", keep=("virtualenvs",)),
    Location(r"%LOCALAPPDATA%\go-build", "category.go_cache"),
    Location(r"%USERPROFILE%\go\pkg\mod\cache\download", "category.go_cache"),
    Location(r"%LOCALAPPDATA%\Pub\Cache", "category.dart_cache"),
    Location(
        r"%LOCALAPPDATA%\Microsoft\VisualStudio\*\ComponentModelCache",
        "category.visual_studio_cache",
    ),
    Location(r"%LOCALAPPDATA%\JetBrains\*\caches", "category.jetbrains_cache"),
    Location(r"%LOCALAPPDATA%\ms-playwright", "category.playwright_cache"),
    Location(r"%LOCALAPPDATA%\Cypress\Cache", "category.cypress_cache"),
    Location(r"%USERPROFILE%\.cache\puppeteer", "category.puppeteer_cache"),
    Location(r"%LOCALAPPDATA%\electron\Cache", "category.electron_cache"),
    Location(r"%LOCALAPPDATA%\node-gyp\Cache", "category.node_gyp_cache"),
    Location(r"%USERPROFILE%\.cache\pre-commit", "category.pre_commit_cache"),
    Location(r"%LOCALAPPDATA%\Unity\cache\packages", "category.unity_cache"),
    Location(r"%LOCALAPPDATA%\UnrealEngine\Common\DerivedDataCache", "category.unreal_cache"),
    Location(
        r"%LOCALAPPDATA%\Microsoft\vscode-cpptools",
        "category.cpptools_cache",
        processes=("Code", "Code - Insiders", "Cursor", "cpptools", "cpptools-srv"),
    ),
    # O DotSlash só vê se o executável existe: um artefacto apagado a meias nunca se repara
    Location(r"%LOCALAPPDATA%\dotslash\*", "category.dotslash_cache", whole=True),
    # Só os arquivos descarregados: os JDK já extraídos ficam
    Location(
        r"%USERPROFILE%\.gradle\jdks",
        "category.gradle_jdk_archives",
        pattern="*.zip",
        min_age_hours=24,
        files_only=True,
    ),
    Location(
        r"%USERPROFILE%\.gradle\daemon\*",
        "category.gradle_logs",
        pattern="*.out.log",
        min_age_hours=LOG_MIN_AGE_HOURS,
        files_only=True,
    ),
    Location(r"%USERPROFILE%\.sonar\cache", "category.sonar_cache", processes=("java", "javaw")),
    *(
        Location(
            rf"%LOCALAPPDATA%\JetBrains\*\{folder}",
            "category.jetbrains_cache",
            min_age_hours=LOG_MIN_AGE_HOURS,
        )
        for folder in ("log", "tmp")
    ),
    Location(
        r"%LOCALAPPDATA%\Google\AndroidStudio*\log",
        "category.android_studio_cache",
        min_age_hours=LOG_MIN_AGE_HOURS,
        processes=("studio64",),
    ),
    Location(r"%USERPROFILE%\.ivy2\cache", "category.ivy_cache"),
    Location(r"%LOCALAPPDATA%\Coursier\Cache\v1", "category.coursier_cache"),
    Location(r"%LOCALAPPDATA%\vcpkg\archives", "category.vcpkg_cache"),
    Location(
        r"%LOCALAPPDATA%\NetBeans\Cache",
        "category.netbeans_cache",
        processes=("netbeans", "netbeans64"),
    ),
    # Só o índice e os arquivos descarregados: os pacotes extraídos podem estar ligados a ambientes
    *(
        location
        for root in (
            rf"{base}\{name}\pkgs"
            for base in ("%USERPROFILE%", "%LOCALAPPDATA%")
            for name in ("anaconda3", "miniconda3", "miniforge3")
        )
        for location in (
            Location(rf"{root}\cache", "category.conda_cache"),
            Location(root, "category.conda_cache", pattern="*.conda", files_only=True),
            Location(root, "category.conda_cache", pattern="*.tar.bz2", files_only=True),
        )
    ),
    Location(r"%USERPROFILE%\.android\cache", "category.android_sdk_cache"),
    Location(r"%USERPROFILE%\.cache\prisma", "category.prisma_cache"),
    Location(r"%LOCALAPPDATA%\node\corepack\v1", "category.corepack_cache"),
    Location(r"%LOCALAPPDATA%\deno", "category.deno_cache", processes=("deno",)),
    Location(r"%LOCALAPPDATA%\electron-builder\Cache", "category.electron_cache"),
    Location(r"%LOCALAPPDATA%\ms-playwright-go", "category.playwright_cache"),
    Location(
        r"%LOCALAPPDATA%\Microsoft\TypeScript",
        "category.typescript_cache",
        processes=("Code", "Code - Insiders", "Cursor"),
    ),
    Location(
        r"%LOCALAPPDATA%\.dartServer",
        "category.dart_analysis_cache",
        processes=("dart", "dartaotruntime"),
    ),
    *(
        Location(rf"%USERPROFILE%\.expo\{folder}", "category.expo_cache")
        for folder in (
            "expo-go",
            "android-apk-cache",
            "template-cache",
            "schema-cache",
            "versions-cache",
            "native-modules-cache",
        )
    ),
)


def _has_global_dart_tools() -> bool:
    tools = Path(os.path.expandvars(r"%LOCALAPPDATA%\Pub\Cache\global_packages"))
    try:
        return any(tools.iterdir())
    except FileNotFoundError:
        return False
    except OSError:
        return True  # sem conseguir ver, a cache fica


def _locations() -> tuple[Location, ...]:
    if not _has_global_dart_tools():
        return LOCATIONS
    return tuple(loc for loc in LOCATIONS if loc.label_key != "category.dart_cache")


def clean_developer_caches(report: Report) -> Outcome:
    caches = clean_locations(_locations(), report)
    extensions = clean_old_extensions(report)
    return Outcome(
        caches.items + extensions.items,
        caches.bytes_freed + extensions.bytes_freed,
        caches.failures + extensions.failures,
        caches.admin_required,
        caches.rows + extensions.rows,
    )


def estimate_developer_caches() -> int:
    return estimate_locations(_locations()) + estimate_old_extensions()


def preview_developer_caches() -> list[tuple[Path, int]]:
    extensions = [(path, folder_size(path)) for path in old_versions()]
    found = [*preview_locations(_locations()), *extensions]
    return sorted(found, key=lambda pair: pair[1], reverse=True)
