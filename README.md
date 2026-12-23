# Caduceus

A Windows diagnostics and maintenance tool with an interactive terminal interface. It analyses your PC, finds problems and runs maintenance tasks from a single menu.

## Requirements

- Windows 10 or 11.
- An Internet connection for the first installation.
- A folder you can write to.

Caduceus needs Python 3.12 or later. [`uv`](https://docs.astral.sh/uv/) installs Python and the project's libraries for you.

## Getting started

```powershell
git clone https://github.com/djDARKWAY/caduceus.git
cd caduceus
.\start.cmd
```

Without Git, download the ZIP from the [repository](https://github.com/djDARKWAY/caduceus) (**Code > Download ZIP**), extract it and double-click `start.cmd`.

Accept the Windows prompt (UAC) to run Caduceus as administrator. The first launch may take a few minutes.

On each launch, the script installs `uv` into `.uv/` if it is missing, creates the `.venv/` virtual environment and installs any missing libraries at the exact versions in `uv.lock`. It never upgrades them: Caduceus runs as administrator, so it only uses versions tested by CI. Library upgrades arrive with new Caduceus releases.

To prepare the environment without opening the app or asking for administrator rights:

```powershell
.\start.cmd -PrepareOnly
```

Once prepared, you can also start the app with `.\.venv\Scripts\python.exe -m caduceus`.

### Offline use

If PyPI cannot be reached, nothing is downloaded and the script uses the installed libraries and the local cache. If the environment is incomplete and the cache is not enough, connect to the Internet and run `start.cmd` again.

### Updates

When a newer stable release exists, Caduceus shows a notice before the menu. Download it from the [releases page](https://github.com/djDARKWAY/caduceus/releases). If the repository is private, set `CADUCEUS_GITHUB_TOKEN` to a token with read access to `Contents`.

### Recovery and logs

If the libraries still fail to import after being installed, the script moves the environment to a `.venv-recovery-*` folder and builds a new one. If that fails too, it restores the old one and may leave a `.venv-failed-*` folder. You can delete these folders once everything works. If Windows reports the environment is in use, close other instances and run `start.cmd` again.

Each launch writes a `startup-*.log` file to `%LOCALAPPDATA%\Caduceus\logs`.

## Usage

- **PC analysis**: measured values, reference limits and the state of each check, ordered by severity. Run one area at a time, a quick analysis or a full one.
- **Manual maintenance**: cleanup, programs, performance and repair.
- **Settings**: Safe mode, analysis reports and the action log.

Navigate with the arrow keys and press Enter to select. `Backspace` goes back and cancels loading, estimates, analyses and disk measurements. Cleanups and other actions that change the PC cannot be cancelled midway.

Options marked `[ADMIN]` need administrator rights.

## PC analysis

Caduceus keeps the last report of each analysis in `%LOCALAPPDATA%\Caduceus\last-analyses.json` and compares the next one with it.

| Key | In a report                                                |
| --- | ---------------------------------------------------------- |
| `D` | Shows what changed since the previous analysis.            |
| `E` | Saves the report as an HTML page and shows it in Explorer. |
| `X` | Ignores or restores warnings.                              |

Values that vary all the time, such as memory in use, only count as changes when their state changes.

**Settings → Analysis reports** can save every report to `%LOCALAPPDATA%\Caduceus\reports`. Reports stay on your PC and are never deleted. They describe your hardware and programs, so check them before sharing.

The network check pings your router and `1.1.1.1` (Cloudflare) and asks your DNS servers for `www.msftconnecttest.com`. These addresses and the limits are set in `config.py`.

## Manual maintenance

### Disk cleanup

| Key         | Action                                                        |
| ----------- | ------------------------------------------------------------- |
| `Space`     | Selects or clears a row.                                      |
| `A`         | Selects or clears all available rows.                         |
| `Enter`     | Opens a list, saves its selection or runs **Clean Selected**. |
| `V`         | Previews the files, when available.                           |
| `Backspace` | Goes back, discarding unsaved choices in a list.              |

Mark the cleanups and list entries you want, then confirm them all at once in **Clean Selected**. The size shown is an estimate, and `?` means some gains are unknown.

#### What is cleaned

- Windows temporary files, logs, crash dumps and system caches.
- Caches, old logs and replaced versions of browsers, apps, game launchers and creative tools. Chromium, Electron, WebView2, Unreal and Unity software is also recognised by its folder structure.
- Caches of development tools and package managers.

Running programs are skipped. Cookies, passwords, history, profiles, projects, licences, installed games and saved games are kept, as are folders that a program calls a cache but that hold your work, such as DJ library analyses or unsaved editor files.

#### Choose with care

- **Maven, Hugging Face, PyTorch and Conan** caches are only removed when selected (`A` included). They are slow to download again, and locally built Maven or Conan packages cannot be recovered.
- **Minecraft backups (TLauncher)** deletes world and modpack backups for good. Worlds in use are not touched.
- **Android emulators and NDK**: a deleted emulator loses its apps and data. A deleted NDK version is downloaded again by projects that need it.
- **Duplicate files** looks for photos, videos, music, documents, archives, disk images and MSI installers in your personal folders. Files must have the same name (ignoring copy marks such as `(1)`) and identical content. One copy of each is kept, and the others are deleted permanently.
- **Docker** removes unused images downloaded from a registry and build cache, both older than 30 days. Local-only images, containers and volumes are kept. See [Docker pruning](https://docs.docker.com/engine/manage-resources/pruning/).
- **Uninstalled app leftovers** removes caches of uninstalled apps and whole folders of known vendors with no program, service or process left. These folders may hold settings, saved games or games, so check each path.
- **Folders with no installed app** lists `AppData\Local`, `AppData\LocalLow` and `AppData\Roaming` folders that nothing on the PC recognises and that have not changed for 30 days. They are not necessarily leftovers. Selected folders go to the Recycle Bin.
- **Empty folders** searches fixed drives and personal folders, skipping Windows, projects and installed programs. In `AppData` and the rest of your user folder, only those empty for 30 days are listed, and the folders Windows creates there are kept. A program may expect one of them, although most recreate it.

### Memory and processes

**Performance → Free memory and processes** frees standby memory (administrator only) and closes programs that are frozen or running in the background without a window. Closing is forced, so unsaved work is lost. Windows processes, services, security software and programs with an open window are left alone.

### Repair

- **Repair Windows files** runs `DISM /RestoreHealth` and then `sfc /scannow`. It can take 30 minutes or more, cannot be cancelled and needs administrator rights.
- **Clear the DNS cache** empties the Windows DNS cache.
- **Reset the network** resets Winsock and TCP/IP. Manually set IP addresses and DNS servers are lost, VPN and proxy software may need setting up again, and a restart is required. It needs administrator rights and Safe mode OFF.

## Supported software

The cleanups target the software below. The list keeps growing, and the [catalog](src/caduceus/maintenance/free_space/catalog/) always has the current one, with the exact locations cleaned.

### Apps

- **Communication**: Discord, Microsoft Teams, New Outlook, Signal, Slack, Telegram, Webex Meetings, Zoom.
- **Games and launchers**: Amazon Games, Battle.net, CurseForge, EA App, Epic Games Launcher, FiveM, GeForce NOW, GOG Galaxy, HoYoPlay, itch, Lunar Client, Minecraft (including TLauncher backups), Modrinth App, Playnite, Prism Launcher, Riot Client, Roblox, Rockstar Games Launcher, Steam, TLauncher, Ubisoft Connect, Wargaming Game Center.
- **Emulators**: BlueStacks, Cemu, Dolphin, DuckStation, PCSX2, PPSSPP, Ryujinx.
- **Creative**: Ableton Live, Adobe Acrobat, Adobe Bridge, Adobe media cache, Affinity, After Effects, Autodesk, Blender, Camtasia, CapCut, Cinema 4D, Clipchamp, DaVinci Resolve, Figma, Filmora, FL Studio, FreeCAD, GIMP, Godot, HandBrake, Inkscape, Kdenlive, Krita, Lightroom, Native Access, OBS Studio, Photoshop and Camera Raw, Shotcut, SketchUp, Substance 3D Painter, TikTok LIVE Studio, Vegas Pro.
- **Media**: calibre, Emby Server, Jellyfin, Kodi, Plex, Spotify, Stremio, VLC.
- **Productivity and AI**: Claude, LibreOffice, Notion, Obsidian, Office add-ins, ShareX, Sublime Text, SumatraPDF.
- **Cloud and downloads**: Dropbox, Google Drive, Hydra, iTunes (artwork cache, iPhone and iPad updates), JDownloader, MEGAsync, Nextcloud, OneDrive, qBittorrent, uTorrent Web.
- **Development**: Cursor, Docker Desktop, GitHub Desktop, MongoDB Compass, pgAdmin, Postman, VS Code, Windsurf.
- **AI models and packages**: Conan, Hugging Face, Maven, PyTorch Hub.
- **Peripherals and utilities**: Corsair iCUE, Elgato Stream Deck, PowerToys, SteelSeries Engine, VirtualBox.
- **Other**: Google Earth, NVIDIA App, NVIDIA Overlay, xrevive.

### Browsers

Arc, Brave, Chrome, Edge, Firefox, Floorp, LibreWolf, Opera, Opera GX, Thunderbird, Tor Browser, Vivaldi, Waterfox, Zen.

### Developer tools

- **JavaScript**: Bun, Corepack, Deno, Electron, Expo, node-gyp, npm, pnpm, Prisma, TypeScript, Yarn.
- **Testing**: Cypress, Playwright, Puppeteer, Selenium, webdriver-manager.
- **Python**: Conda, pip, Poetry, pre-commit, uv.
- **Java and Scala**: Coursier, Gradle, NetBeans, sbt and Ivy.
- **Android and Dart**: Android SDK, Android Studio, Dart.
- **Other languages**: Cargo, Composer, Go, NuGet, RubyGems.
- **Build and C/C++**: Bazel, ccache, C/C++ IntelliSense, vcpkg, Visual Studio.
- **Game engines**: Unity, Unity Hub, Unreal Engine.
- **Tools**: Codex, DotSlash, JetBrains IDEs, MongoDB, Scoop, SonarQube.

## Development

With [`uv` installed](https://docs.astral.sh/uv/getting-started/installation/), install the development dependencies and run the checks:

```powershell
uv sync --locked --extra dev
uv run --no-sync pytest
uv run --no-sync ruff check
uv run --no-sync ruff format --check
uv run --no-sync mypy
uv run --no-sync vulture
uv run --no-sync pip-audit --skip-editable
```

Markdown and JSON formatting is checked with Node.js:

```powershell
npm ci
npm run format:check
```

[CI](.github/workflows/ci.yml) runs these checks on Windows with Python 3.12 and 3.13 on every push and pull request.

- **Update dependencies**: run `uv lock --upgrade`, repeat the checks and commit `uv.lock`.
- **Publish a release**: create a stable GitHub release tagged `vMAJOR.MINOR.PATCH`. A Git tag alone is not detected.
- **Add a program to the cleanups**: add a `Software` entry to `apps.py`, `browsers.py` or `developer.py` in `src/caduceus/maintenance/free_space/catalog/`, with its name, locations and the processes that must be closed. Then add it to [Supported software](#supported-software): a test fails until you do.

## Troubleshooting

| Problem                                   | Solution                                                                                                   |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| The Internet check fails while connected. | Check HTTPS access to `pypi.org`, including proxy and firewall rules. `astral.sh` and GitHub are used too. |
| Missing libraries or installation errors. | Run `.\start.cmd -PrepareOnly` while online and check the latest `startup-*.log`.                          |
