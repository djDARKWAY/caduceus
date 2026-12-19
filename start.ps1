<#
.SYNOPSIS
    Prepara o ambiente Python do Caduceus e abre a aplicacao.
.PARAMETER PrepareOnly
    Instala e verifica as dependencias sem abrir o menu interativo.
#>
param([switch]$PrepareOnly)

$ErrorActionPreference = 'Stop'
$script:startupLog = $null

function Initialize-StartupLog {
    try {
        $folder = Join-Path $env:LOCALAPPDATA 'Caduceus\logs'
        $null = New-Item -ItemType Directory -Path $folder -Force
        $script:startupLog = Join-Path $folder "startup-$(Get-Date -Format 'yyyyMMdd-HHmmssfff')-$PID.log"
        Set-Content -LiteralPath $script:startupLog -Value "Caduceus - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Encoding UTF8
        Write-Host "[Caduceus] Registo de arranque: $script:startupLog"
    }
    catch {
        $script:startupLog = $null
        Write-Warning 'Nao foi possivel criar o registo de arranque. A preparacao continua.'
    }
}

function Write-Startup([string]$Message, [switch]$Warning) {
    if ($Warning) {
        Write-Warning $Message
    }
    else {
        Write-Host $Message
    }
    if ($script:startupLog) {
        try {
            Add-Content -LiteralPath $script:startupLog -Value "$(Get-Date -Format 'HH:mm:ss') $Message" -Encoding UTF8
        }
        catch {
            $script:startupLog = $null
            Write-Warning 'Nao foi possivel continuar a escrever o registo de arranque.'
        }
    }
}

function Invoke-LoggedCommand([string]$Executable, [string[]]$Arguments) {
    # No PowerShell 5.1, a saida de erro de um programa nativo nao deve interromper o pipeline.
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = 1
    try {
        & $Executable @Arguments 2>&1 | ForEach-Object { Write-Startup ([string]$_) }
        return $global:LASTEXITCODE
    }
    catch {
        Write-Startup $_.Exception.Message -Warning
        return 1
    }
}

function Enter-Preparation {
    $lockPath = Join-Path $PSScriptRoot '.caduceus-start.lock'
    $deadline = (Get-Date).AddMinutes(3)
    while ($true) {
        try {
            return [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
        }
        catch [System.IO.IOException] {
            if ((Get-Date) -ge $deadline) {
                throw 'Outra preparacao do Caduceus esta em curso. Tenta novamente mais tarde.'
            }
            Start-Sleep -Seconds 1
        }
    }
}

function Test-ConnectionTo([string]$Uri) {
    try {
        $null = Invoke-WebRequest -Uri $Uri -Method Head -UseBasicParsing -TimeoutSec 5
        return $true
    }
    catch {
        return $false
    }
}

function Find-Uv {
    $localUv = Join-Path $PSScriptRoot '.uv\uv.exe'
    if (Test-Path -LiteralPath $localUv -PathType Leaf) {
        return $localUv
    }
    $command = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }
    $userUv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (Test-Path -LiteralPath $userUv -PathType Leaf) {
        return $userUv
    }
    return $null
}

function Install-Uv {
    $installerUrl = 'https://astral.sh/uv/install.ps1'
    if (-not (Test-ConnectionTo $installerUrl)) {
        throw 'O instalador do uv esta inacessivel. Verifica a ligacao a astral.sh e tenta novamente.'
    }

    # O instalador oficial fica isolado na pasta do projeto.
    $previousInstallDir = $env:UV_UNMANAGED_INSTALL
    $env:UV_UNMANAGED_INSTALL = Join-Path $PSScriptRoot '.uv'
    $installer = Join-Path ([System.IO.Path]::GetTempPath()) "caduceus-uv-$([guid]::NewGuid()).ps1"
    try {
        Invoke-WebRequest -Uri $installerUrl -UseBasicParsing -TimeoutSec 30 -OutFile $installer
        $result = Invoke-LoggedCommand "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $installer)
        if ($result -ne 0) {
            throw 'O instalador do uv falhou. Consulta a mensagem acima.'
        }
    }
    finally {
        if (Test-Path -LiteralPath $installer) {
            Remove-Item -LiteralPath $installer -Force
        }
        $env:UV_UNMANAGED_INSTALL = $previousInstallDir
    }
}

function Find-CaduceusUpdate([string]$Token) {
    $releases = 'https://api.github.com/repos/djDARKWAY/caduceus/releases/latest'
    try {
        $source = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'src\caduceus\__init__.py') -Raw
        if ($source -notmatch '__version__\s*=\s*["''](\d+\.\d+\.\d+)["'']') {
            throw 'A versao local nao segue o formato MAJOR.MINOR.PATCH.'
        }
        $current = [version]$Matches[1]
        $headers = @{
            'Accept' = 'application/vnd.github+json'
            'User-Agent' = 'Caduceus'
        }
        if ($Token) {
            $headers['Authorization'] = "Bearer $Token"
        }
        $release = Invoke-RestMethod -Uri $releases -TimeoutSec 5 -MaximumRedirection 0 -Headers $headers
        if ($release.draft -or $release.prerelease -or $release.tag_name -notmatch '^v?(\d+\.\d+\.\d+)$') {
            Write-Startup '[Caduceus] A release publicada nao tem uma versao estavel reconhecida.'
            return $null
        }
        $latest = [version]$Matches[1]
        if ($latest -gt $current) {
            Write-Startup "[Caduceus] Nova versao disponivel (v$latest). https://github.com/djDARKWAY/caduceus/releases"
            return $latest.ToString()
        }
        Write-Startup "[Caduceus] Versao local v$current. Ultima release v$latest."
    }
    catch {
        if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) {
            Write-Startup '[Caduceus] O GitHub nao disponibiliza uma release acessivel para este repositorio.'
        }
        else {
            $message = $_.Exception.Message
            if ($Token) {
                $message = $message.Replace($Token, '[redacted]')
            }
            Write-Startup "[Caduceus] Nao foi possivel consultar a ultima release do GitHub: $message"
        }
    }
    return $null
}

function Sync-Environment([string]$Uv, [bool]$Online) {
    if ($Online) {
        Write-Startup '[Caduceus] A instalar dependencias em falta e procurar atualizacoes...'
        if ((Invoke-LoggedCommand $Uv @('sync', '--project', $PSScriptRoot, '--upgrade', '--inexact')) -eq 0) {
            return $true
        }
        Write-Startup 'A preparacao online falhou. A tentar usar as dependencias locais.' -Warning
    }
    Write-Startup 'Modo offline: as atualizacoes e os downloads foram suspensos.' -Warning
    return (Invoke-LoggedCommand $Uv @('sync', '--project', $PSScriptRoot, '--offline', '--locked', '--inexact')) -eq 0
}

function Test-Environment([string]$Python) {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        Write-Startup '[Caduceus] O interpretador do ambiente virtual esta em falta.'
        return $false
    }
    return (Invoke-LoggedCommand $Python @('-c', 'from caduceus.__main__ import main; from caduceus.controllers.app import run')) -eq 0
}

function Repair-Environment([string]$Uv, [string]$Python, [bool]$Online) {
    $environment = Join-Path $PSScriptRoot '.venv'
    $suffix = [guid]::NewGuid().ToString('N')
    $backup = Join-Path $PSScriptRoot ".venv-recovery-$suffix"
    Write-Startup '[Caduceus] Ambiente virtual incompleto ou corrompido. A recuperar...' -Warning
    # O ambiente antigo fica guardado ate a nova instalacao ser validada.
    Rename-Item -LiteralPath $environment -NewName (Split-Path -Leaf $backup)
    Write-Startup "[Caduceus] Ambiente anterior guardado em $backup"
    try {
        if (-not (Sync-Environment $Uv $Online) -or -not (Test-Environment $Python)) {
            throw 'Nao foi possivel validar o ambiente virtual recriado.'
        }
        Write-Startup "[Caduceus] Ambiente recuperado. Copia anterior: $backup"
    }
    catch {
        if (Test-Path -LiteralPath $environment) {
            Rename-Item -LiteralPath $environment -NewName ".venv-failed-$suffix"
        }
        Rename-Item -LiteralPath $backup -NewName '.venv'
        throw "A recuperacao falhou. O ambiente anterior foi reposto. $($_.Exception.Message)"
    }
}

Push-Location -LiteralPath $PSScriptRoot
$previousEnvironment = $env:UV_PROJECT_ENVIRONMENT
$previousUpdate = $env:CADUCEUS_AVAILABLE_VERSION
$releaseToken = $env:CADUCEUS_GITHUB_TOKEN
$env:CADUCEUS_GITHUB_TOKEN = $null
$preparationLock = $null
try {
    Initialize-StartupLog
    Write-Startup '[Caduceus] A aguardar acesso ao ambiente do projeto...'
    $preparationLock = Enter-Preparation
    Write-Startup '[Caduceus] A verificar a ligacao a internet...'
    $online = Test-ConnectionTo 'https://pypi.org/simple/'
    $env:CADUCEUS_AVAILABLE_VERSION = $null
    if ($online) {
        $env:CADUCEUS_AVAILABLE_VERSION = Find-CaduceusUpdate $releaseToken
    }
    else {
        Write-Startup '[Caduceus] PyPI inacessivel. A verificacao de releases foi suspensa.'
    }
    $uv = Find-Uv
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $PSScriptRoot '.venv'
    $python = Join-Path $env:UV_PROJECT_ENVIRONMENT 'Scripts\python.exe'

    if ($online -and -not $uv) {
        Write-Startup '[Caduceus] A instalar o uv...'
        try {
            Install-Uv
            $uv = Find-Uv
            if (-not $uv) {
                throw 'Nao foi possivel localizar o uv depois da instalacao.'
            }
        }
        catch {
            Write-Startup $_.Exception.Message -Warning
            $online = $false
        }
    }

    $synced = $true
    if ($uv) {
        $synced = Sync-Environment $uv $online
    }
    else {
        Write-Startup 'O uv nao esta disponivel. A verificar as bibliotecas do ambiente existente.' -Warning
    }

    if (-not (Test-Environment $python)) {
        if (-not $uv -or -not (Test-Path -LiteralPath $env:UV_PROJECT_ENVIRONMENT)) {
            throw 'O ambiente Python esta incompleto. Volta a executar start.cmd com acesso a internet.'
        }
        $repairOnline = $online -and (Test-ConnectionTo 'https://pypi.org/simple/')
        Repair-Environment $uv $python $repairOnline
        $synced = $true
    }
    if (-not $synced) {
        throw 'Nao foi possivel sincronizar as dependencias. Verifica a ligacao a internet e tenta novamente.'
    }

    Write-Startup '[Caduceus] Ambiente preparado.'
    $preparationLock.Dispose()
    $preparationLock = $null
    if (-not $PrepareOnly) {
        Write-Startup '[Caduceus] A abrir a aplicacao...'
        & $python -m caduceus --prepared
        $result = $LASTEXITCODE
        Write-Startup "[Caduceus] Aplicacao terminada (codigo $result)."
        exit $result
    }
    exit 0
}
catch {
    Write-Startup "[Caduceus] $($_.Exception.Message)" -Warning
    exit 1
}
finally {
    if ($preparationLock) {
        $preparationLock.Dispose()
    }
    $env:UV_PROJECT_ENVIRONMENT = $previousEnvironment
    $env:CADUCEUS_AVAILABLE_VERSION = $previousUpdate
    $env:CADUCEUS_GITHUB_TOKEN = $releaseToken
    Pop-Location
}
