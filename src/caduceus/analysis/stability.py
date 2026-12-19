"""
Estabilidade

Procura nos registos de eventos do Windows os sinais de que o PC não está estável: os encerramentos
inesperados (evento 41 do Kernel-Power: o PC desligou ou reiniciou sem se encerrar, por falta de
energia, sobreaquecimento ou falha), os ecrãs azuis (evento 1001 do WER-SystemErrorReporting, que
o Windows regista no arranque seguinte) e as falhas de programas (evento 1000 do Application
Error), com os que mais falham. Nenhuma destas leituras exige administrador.
"""

from caduceus.analysis.findings import Analysis, Finding, Status, as_children, grouped
from caduceus.config import (
    APP_CRASH_ATTENTION,
    APP_CRASH_WINDOW_DAYS,
    STABILITY_FAILURES_ATTENTION,
    STABILITY_FAILURES_PROBLEM,
    STABILITY_WINDOW_DAYS,
)
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.powershell import json_records, run_powershell

_TOP_PROGRAMS = 3
_LISTED_SHUTDOWNS = 5
_UNREADABLE = "analysis.unreadable"
# Um evento sem resultados não é um erro (`NoMatchingEventsFound`); qualquer outra falha deixa a
# contagem por ler (`$null`), para nunca passar por «nenhum». A vírgula impede o PowerShell de
# transformar uma lista vazia em `$null`
_SCRIPT = """
function Read-Events($log, $provider, $id, $days) {
  try {
    , @(Get-WinEvent -ErrorAction Stop -FilterHashtable @{
      LogName = $log; ProviderName = $provider; Id = $id; StartTime = (Get-Date).AddDays(-$days)
    })
  } catch {
    if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') { , @() } else { $null }
  }
}
function Summarize($kind, $events) {
  if ($null -eq $events) { return [pscustomobject]@{ Kind = $kind; Count = $null; Last = '' } }
  $last = if ($events.Count) { $events[0].TimeCreated.ToString('yyyy-MM-dd') } else { '' }
  [pscustomobject]@{ Kind = $kind; Count = $events.Count; Last = $last }
}
$shutdowns = Read-Events 'System' 'Microsoft-Windows-Kernel-Power' 41 <STABILITY_DAYS>
$bugchecks = Read-Events 'System' 'Microsoft-Windows-WER-SystemErrorReporting' 1001 <STABILITY_DAYS>
$crashes = Read-Events 'Application' 'Application Error' 1000 <CRASH_DAYS>
$records = @((Summarize 'shutdowns' $shutdowns), (Summarize 'bugchecks' $bugchecks),
  (Summarize 'crashes' $crashes))
$hardware = 'Microsoft-Windows-WHEA-Logger', 'disk', 'stornvme', 'storahci', 'nvlddmkm',
  'amdkmdag', 'amdwddmg', 'igfx', 'Display'
foreach ($event in @($shutdowns | Select-Object -First <LISTED>)) {
  $data = @{}
  foreach ($node in ([xml]$event.ToXml()).Event.EventData.Data) {
    $data[$node.Name] = $node.'#text'
  }
  $boot = Get-WinEvent -MaxEvents 1 -ErrorAction SilentlyContinue -FilterHashtable @{
    LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-General'; Id = 12
    EndTime = $event.TimeCreated
  }
  $back = if ($boot) { $boot.TimeCreated } else { $event.TimeCreated }
  $last = Get-WinEvent -MaxEvents 1 -ErrorAction SilentlyContinue -FilterHashtable @{
    LogName = 'System'; EndTime = $back.AddSeconds(-1)
  }
  $source = ''
  if ($last) {
    $errors = Get-WinEvent -ErrorAction SilentlyContinue -FilterHashtable @{
      LogName = 'System'; Level = 1, 2, 3
      StartTime = $last.TimeCreated.AddMinutes(-15); EndTime = $last.TimeCreated
    }
    $culprit = $errors | Where-Object { $hardware -contains $_.ProviderName } |
      Select-Object -First 1
    if ($culprit) { $source = $culprit.ProviderName }
  }
  $records += [pscustomobject]@{
    Kind = 'shutdown'; Back = $back.ToString('yyyy-MM-dd HH:mm')
    Alive = if ($last) { $last.TimeCreated.ToString('yyyy-MM-dd HH:mm') } else { '' }
    Bugcheck = [int64]$data['BugcheckCode']
    Button = ($data['PowerButtonTimestamp'] -and $data['PowerButtonTimestamp'] -ne '0') -or
      $data['LongPowerButtonPressDetected'] -eq 'true'
    Source = $source
  }
}
if ($crashes) {
  $groups = $crashes | Group-Object { "$($_.Properties[0].Value)" }
  $records += $groups | Sort-Object Count -Descending | Select-Object -First <TOP> |
    ForEach-Object {
      [pscustomobject]@{ Kind = 'crash'; Name = $_.Name; Count = $_.Count }
    }
}
ConvertTo-Json -InputObject $records -Compress
"""
SCRIPT = (
    _SCRIPT.replace("<STABILITY_DAYS>", str(STABILITY_WINDOW_DAYS))
    .replace("<CRASH_DAYS>", str(APP_CRASH_WINDOW_DAYS))
    .replace("<TOP>", str(_TOP_PROGRAMS))
    .replace("<LISTED>", str(_LISTED_SHUTDOWNS))
)


def _count(record: dict[str, object] | None) -> int | None:
    value = record.get("Count") if record is not None else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _by_kind(records: list[dict[str, object]], kind: str) -> dict[str, object] | None:
    return next((record for record in records if record.get("Kind") == kind), None)


def failures_status(count: int) -> Status:
    if count >= STABILITY_FAILURES_PROBLEM:
        return Status.PROBLEM
    return Status.ATTENTION if count >= STABILITY_FAILURES_ATTENTION else Status.OK


def _failure_finding(label_key: str, record: dict[str, object] | None, reason_key: str) -> Finding:
    """Os encerramentos inesperados ou os ecrãs azuis: quantos e quando foi o último."""
    count = _count(record)
    if count is None:
        return Finding(label_key, _UNREADABLE, Status.UNCHECKED)
    status = failures_status(count)
    limit = STABILITY_FAILURES_PROBLEM if status is Status.PROBLEM else STABILITY_FAILURES_ATTENTION
    values = {
        "count": str(count),
        "days": str(STABILITY_WINDOW_DAYS),
        "last": str((record or {}).get("Last", "")),
        "limit": str(limit),
        "attention": str(STABILITY_FAILURES_ATTENTION),
        "problem": str(STABILITY_FAILURES_PROBLEM),
    }
    result_key = (
        "analysis.stability.failures.last"
        if count and values["last"]
        else "analysis.stability.count_period"
    )
    return Finding(
        label_key,
        result_key,
        status,
        values,
        reason_key=reason_key,
        reference_key="analysis.reference.failures",
    )


def _shutdown_finding(record: dict[str, object]) -> Finding:
    """Um encerramento inesperado: quando o PC voltou e o que o Windows sabe dizer da causa."""
    values = {
        "back": str(record.get("Back", "")) or "-",
        "alive": str(record.get("Alive", "")) or "-",
        "source": str(record.get("Source", "")),
    }
    bugcheck = record.get("Bugcheck")
    if isinstance(bugcheck, int) and bugcheck:
        values["code"] = f"0x{bugcheck:X}"
        cause = "bugcheck"
    elif record.get("Button") is True:
        cause = "button"
    elif values["source"]:
        cause = "hardware"
    else:
        cause = "power"
    return Finding(
        "analysis.stability.shutdown", f"analysis.stability.shutdown.{cause}", values=values
    )


def _crashes_finding(record: dict[str, object] | None) -> Finding:
    count = _count(record)
    if count is None:
        return Finding("analysis.stability.crashes", _UNREADABLE, Status.UNCHECKED)
    status = Status.ATTENTION if count >= APP_CRASH_ATTENTION else Status.OK
    values = {
        "count": str(count),
        "days": str(APP_CRASH_WINDOW_DAYS),
        "limit": str(APP_CRASH_ATTENTION),
        "last": str((record or {}).get("Last", "")),
    }
    return Finding(
        "analysis.stability.crashes",
        "analysis.stability.failures.last"
        if count and values["last"]
        else "analysis.stability.count_period",
        status,
        values,
        reason_key="analysis.reason.app_crashes",
        reference_key="analysis.reference.crashes",
    )


def stability_analysis(records: list[dict[str, object]] | None) -> Analysis:
    """O relatório da estabilidade; `records` é None quando os registos não se conseguiram ler."""
    if records is None:
        return Analysis((Finding("analysis.stability.shutdowns", _UNREADABLE, Status.UNCHECKED),))
    shutdowns = _failure_finding(
        "analysis.stability.shutdowns",
        _by_kind(records, "shutdowns"),
        "analysis.reason.shutdowns",
    )
    bugchecks = _failure_finding(
        "analysis.stability.bugchecks", _by_kind(records, "bugchecks"), "analysis.reason.bugchecks"
    )
    crashes = _crashes_finding(_by_kind(records, "crashes"))
    programs = [
        Finding(
            "analysis.stability.crash_program",
            "analysis.count",
            values={"name": str(record.get("Name", "")) or "-", "count": str(_count(record) or 0)},
        )
        for record in records
        if record.get("Kind") == "crash"
    ]
    each = [_shutdown_finding(r) for r in records if r.get("Kind") == "shutdown"]
    findings = grouped(
        [shutdowns, *as_children(each)], [bugchecks], [crashes, *as_children(programs)]
    )
    suggestions = (
        *(("analysis.stability.suggestion.shutdowns",) if shutdowns.needs_action else ()),
        *(("analysis.stability.suggestion.bugchecks",) if bugchecks.needs_action else ()),
        *(("analysis.stability.suggestion.crashes",) if crashes.needs_action else ()),
    )
    return Analysis(findings, suggestions)


def analyze_stability(report: Report) -> Outcome:
    report(Step("analysis.stability.step", 0, 0))
    return Outcome(0, 0, analysis=stability_analysis(json_records(run_powershell(SCRIPT))))
