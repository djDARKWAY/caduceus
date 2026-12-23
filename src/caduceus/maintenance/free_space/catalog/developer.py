"""
Catálogo de programação

As caches de pacotes, ferramentas e IDE que a limpeza das caches de programação apaga, todas de
uma vez. Os projetos, os ambientes virtuais e o que está instalado ficam.

Onde há pacotes extraídos ou programas, cada pasta apaga-se inteira ou fica inteira (`whole`).
Ficheiro a ficheiro, os que estão em uso e os recentes ficavam sozinhos, e a ferramenta dava a
pasta como completa.
"""

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.free_space.catalog.software import Software, folders, locations_of
from caduceus.maintenance.free_space.cleaner import Location

_WEBDRIVERS = ("chromedriver", "geckodriver", "msedgedriver")

_CONDA_PACKAGES = tuple(
    rf"{base}\{name}\pkgs"
    for base in ("%USERPROFILE%", "%LOCALAPPDATA%")
    for name in ("anaconda3", "miniconda3", "miniforge3")
)

SOFTWARE = (
    Software(
        "category.npm_cache", "npm cache", (Location(r"%LOCALAPPDATA%\npm-cache", whole=True),)
    ),
    Software(
        "category.pnpm_cache",
        "pnpm cache",
        folders("%LOCALAPPDATA%", r"pnpm\store", "pnpm-cache", whole=True),
    ),
    Software(
        "category.yarn_cache",
        "Yarn cache",
        folders(r"%LOCALAPPDATA%\Yarn", "Cache", r"Berry\cache", whole=True),
    ),
    Software(
        "category.bun_cache",
        "Bun cache",
        (Location(r"%USERPROFILE%\.bun\install\cache", whole=True),),
    ),
    Software(
        "category.composer_cache",
        "Composer cache",
        folders(r"%LOCALAPPDATA%\Composer", "files", "repo"),
    ),
    Software("category.pip_cache", "pip cache", (Location(r"%LOCALAPPDATA%\pip\Cache"),)),
    Software(
        "category.nuget_cache",
        "NuGet cache",
        folders(r"%LOCALAPPDATA%\NuGet", "v3-cache", "plugins-cache"),
    ),
    Software(
        "category.gradle_cache",
        "Gradle cache",
        (Location(r"%USERPROFILE%\.gradle\caches", whole=True),),
    ),
    # Uma distribuição apagada a meio fica estragada: só com o Gradle e o Android Studio fechados
    Software(
        "category.gradle_wrapper",
        "Gradle versions",
        (Location(r"%USERPROFILE%\.gradle\wrapper\dists", pattern="gradle-*", whole=True),),
        processes=("java", "javaw", "studio64"),
    ),
    Software(
        "category.android_studio_cache",
        "Android Studio cache",
        (
            Location(r"%LOCALAPPDATA%\Google\AndroidStudio*\caches"),
            Location(r"%LOCALAPPDATA%\Google\AndroidStudio*\log", min_age_hours=LOG_MIN_AGE_HOURS),
        ),
        processes=("studio64",),
    ),
    Software(
        "category.codex_runtimes",
        "Codex runtimes",
        (Location(r"%USERPROFILE%\.cache\codex-runtimes", whole=True),),
        processes=("codex",),
    ),
    Software(
        "category.mongodb_binaries",
        "MongoDB binaries",
        (Location(r"%USERPROFILE%\.cache\mongodb-binaries"),),
        processes=("mongod",),
    ),
    Software(
        "category.cargo_cache",
        "Cargo cache",
        folders(r"%USERPROFILE%\.cargo\registry", "cache", "src", whole=True),
    ),
    Software("category.uv_cache", "uv cache", (Location(r"%LOCALAPPDATA%\uv\cache", whole=True),)),
    Software(
        "category.poetry_cache",
        "Poetry cache",
        (Location(r"%LOCALAPPDATA%\pypoetry\Cache", keep=("virtualenvs",)),),
    ),
    Software(
        "category.go_cache",
        "Go cache",
        (
            Location(r"%LOCALAPPDATA%\go-build"),
            Location(r"%USERPROFILE%\go\pkg\mod\cache\download"),
        ),
    ),
    Software(
        "category.dart_cache", "Dart cache", (Location(r"%LOCALAPPDATA%\Pub\Cache", whole=True),)
    ),
    Software(
        "category.visual_studio_cache",
        "Visual Studio component cache",
        (Location(r"%LOCALAPPDATA%\Microsoft\VisualStudio\*\ComponentModelCache"),),
    ),
    Software(
        "category.jetbrains_cache",
        "JetBrains IDE caches",
        (
            Location(r"%LOCALAPPDATA%\JetBrains\*\caches"),
            *(
                Location(rf"%LOCALAPPDATA%\JetBrains\*\{folder}", min_age_hours=LOG_MIN_AGE_HOURS)
                for folder in ("log", "tmp")
            ),
        ),
    ),
    Software(
        "category.playwright_cache",
        "Playwright browsers",
        folders("%LOCALAPPDATA%", "ms-playwright", "ms-playwright-go", whole=True),
    ),
    Software(
        "category.cypress_cache",
        "Cypress cache",
        (Location(r"%LOCALAPPDATA%\Cypress\Cache", whole=True),),
    ),
    Software(
        "category.puppeteer_cache",
        "Puppeteer browsers",
        (Location(r"%USERPROFILE%\.cache\puppeteer", whole=True),),
    ),
    Software(
        "category.electron_cache",
        "Electron downloads",
        folders("%LOCALAPPDATA%", r"electron\Cache", r"electron-builder\Cache", whole=True),
    ),
    Software(
        "category.node_gyp_cache",
        "node-gyp cache",
        (Location(r"%LOCALAPPDATA%\node-gyp\Cache", whole=True),),
    ),
    Software(
        "category.pre_commit_cache",
        "pre-commit cache",
        (Location(r"%USERPROFILE%\.cache\pre-commit", whole=True),),
    ),
    Software(
        "category.unity_cache",
        "Unity package cache",
        (Location(r"%LOCALAPPDATA%\Unity\cache\packages", whole=True),),
    ),
    Software(
        "category.unreal_cache",
        "Unreal Engine derived data cache",
        (Location(r"%LOCALAPPDATA%\UnrealEngine\Common\DerivedDataCache"),),
    ),
    Software(
        "category.cpptools_cache",
        "C/C++ IntelliSense database",
        (Location(r"%LOCALAPPDATA%\Microsoft\vscode-cpptools"),),
        processes=("Code", "Code - Insiders", "Cursor", "cpptools", "cpptools-srv"),
    ),
    # O DotSlash só vê se o executável existe: um artefacto apagado a meias nunca se repara
    Software(
        "category.dotslash_cache",
        "DotSlash cache",
        (Location(r"%LOCALAPPDATA%\dotslash\*", whole=True),),
    ),
    # Só os arquivos descarregados: os JDK já extraídos ficam
    Software(
        "category.gradle_jdk_archives",
        "Gradle JDK downloads",
        (
            Location(
                r"%USERPROFILE%\.gradle\jdks", pattern="*.zip", min_age_hours=24, files_only=True
            ),
        ),
    ),
    Software(
        "category.gradle_logs",
        "Gradle daemon logs",
        (
            Location(
                r"%USERPROFILE%\.gradle\daemon\*",
                pattern="*.out.log",
                min_age_hours=LOG_MIN_AGE_HOURS,
                files_only=True,
            ),
        ),
    ),
    Software(
        "category.sonar_cache",
        "SonarQube cache",
        (Location(r"%USERPROFILE%\.sonar\cache"),),
        processes=("java", "javaw"),
    ),
    Software("category.ivy_cache", "sbt and Ivy cache", (Location(r"%USERPROFILE%\.ivy2\cache"),)),
    Software(
        "category.coursier_cache",
        "Coursier cache",
        (Location(r"%LOCALAPPDATA%\Coursier\Cache\v1"),),
    ),
    Software(
        "category.vcpkg_cache",
        "vcpkg binary cache",
        (Location(r"%LOCALAPPDATA%\vcpkg\archives"),),
    ),
    Software(
        "category.netbeans_cache",
        "NetBeans cache",
        (Location(r"%LOCALAPPDATA%\NetBeans\Cache"),),
        processes=("netbeans", "netbeans64"),
    ),
    # Só o índice e os arquivos descarregados: os pacotes extraídos podem estar ligados a ambientes
    Software(
        "category.conda_cache",
        "Conda downloaded packages",
        tuple(
            location
            for root in _CONDA_PACKAGES
            for location in (
                Location(rf"{root}\cache"),
                Location(root, pattern="*.conda", files_only=True),
                Location(root, pattern="*.tar.bz2", files_only=True),
            )
        ),
    ),
    Software(
        "category.android_sdk_cache",
        "Android SDK cache",
        (Location(r"%USERPROFILE%\.android\cache"),),
    ),
    Software(
        "category.prisma_cache",
        "Prisma cache",
        (Location(r"%USERPROFILE%\.cache\prisma", whole=True),),
    ),
    Software(
        "category.corepack_cache",
        "Corepack cache",
        (Location(r"%LOCALAPPDATA%\node\corepack\v1", whole=True),),
    ),
    Software(
        "category.deno_cache",
        "Deno cache",
        (Location(r"%LOCALAPPDATA%\deno", whole=True),),
        processes=("deno",),
    ),
    Software(
        "category.typescript_cache",
        "TypeScript cache",
        (Location(r"%LOCALAPPDATA%\Microsoft\TypeScript"),),
        processes=("Code", "Code - Insiders", "Cursor"),
    ),
    Software(
        "category.dart_analysis_cache",
        "Dart analysis cache",
        (Location(r"%LOCALAPPDATA%\.dartServer"),),
        processes=("dart", "dartaotruntime"),
    ),
    Software(
        "category.expo_cache",
        "Expo cache",
        folders(
            r"%USERPROFILE%\.expo",
            "expo-go",
            "android-apk-cache",
            "template-cache",
            "schema-cache",
            "versions-cache",
            "native-modules-cache",
            whole=True,
        ),
    ),
    # Só o índice e os arquivos `.gem`: as bibliotecas instaladas estão ao lado, na `gems`
    Software(
        "category.rubygems_cache",
        "RubyGems cache",
        (
            *folders("%USERPROFILE%", r".gem\specs", r".cache\gem\specs"),
            *(
                Location(rf"%USERPROFILE%\{root}\ruby\*\cache", pattern="*.gem", files_only=True)
                for root in (".gem", r".local\share\gem")
            ),
        ),
        processes=("ruby",),
    ),
    # A `se-config.toml` é a configuração que o utilizador escreveu
    Software(
        "category.selenium_cache",
        "Selenium drivers and browsers",
        (Location(r"%USERPROFILE%\.cache\selenium", keep=("se-config.toml",), whole=True),),
        processes=("selenium-manager", *_WEBDRIVERS),
    ),
    Software(
        "category.webdriver_manager_cache",
        "webdriver-manager drivers",
        (
            Location(r"%USERPROFILE%\.wdm", pattern="drivers", whole=True),
            Location(r"%USERPROFILE%\.wdm", pattern="drivers.json", files_only=True),
        ),
        processes=_WEBDRIVERS,
    ),
    Software(
        "category.scoop_cache",
        "Scoop downloads",
        (Location(r"%USERPROFILE%\scoop\cache"),),
    ),
    # A `contents`, ao lado, está ligada às compilações já feitas
    Software(
        "category.bazel_cache",
        "Bazel repository cache",
        (Location(r"%USERPROFILE%\_bazel_*\cache\repos\v1\content_addressable"),),
        processes=("bazel", "bazelisk"),
    ),
    Software(
        "category.ccache",
        "ccache",
        tuple(
            Location(root, keep=("ccache.conf",))
            for root in (r"%LOCALAPPDATA%\ccache", r"%USERPROFILE%\.ccache")
        ),
        processes=("ccache",),
    ),
)

LOCATIONS = locations_of(SOFTWARE)
