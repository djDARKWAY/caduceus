"""
Rede

Mostra a ligação que o PC usa para sair para a Internet e como ela responde: o sinal do Wi-Fi, o
tempo de resposta e as perdas até ao router e até à Internet (`ping`), e o tempo de cada servidor
DNS. Um router ou um endereço que não responde ao `ping` fica «não verificado», porque muitos o
ignoram de propósito. O sinal vem do `netsh`, cujo texto muda com o idioma do Windows: lê-se a única
percentagem que ele escreve.
"""

from caduceus.analysis.findings import Analysis, Finding, Status, grouped
from caduceus.config import (
    DNS_ATTENTION_MS,
    DNS_TEST_NAME,
    NETWORK_LATENCY_ATTENTION_MS,
    NETWORK_LATENCY_PROBLEM_MS,
    NETWORK_LOSS_ATTENTION_PERCENT,
    NETWORK_LOSS_PROBLEM_PERCENT,
    PING_COUNT,
    PING_HOST,
    ROUTER_LATENCY_ATTENTION_MS,
    ROUTER_LATENCY_PROBLEM_MS,
    WIFI_SIGNAL_ATTENTION_PERCENT,
    WIFI_SIGNAL_PROBLEM_PERCENT,
)
from caduceus.maintenance.actions import Outcome, Report, Step
from caduceus.maintenance.powershell import json_records, run_powershell

_UNREADABLE = "analysis.unreadable"
# O meio físico 9 é o Wi-Fi (`NdisPhysicalMediumNative802_11`). O `ping` desiste ao fim de três
# falhas seguidas, para um endereço que não responde não atrasar a análise
_SCRIPT = """
$records = @()
$online = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object {
  $_.IPv4Connectivity -eq 'Internet' -or $_.IPv6Connectivity -eq 'Internet'
}).Count -gt 0
$route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
  Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
$adapter = if ($route) {
  Get-NetAdapter -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue
}
$records += [pscustomobject]@{
  Kind = 'connection'; Online = $online; Name = "$($adapter.InterfaceDescription)"
}
if ($adapter -and [int]$adapter.NdisPhysicalMedium -eq 9) {
  $signal = [regex]::Match((netsh wlan show interfaces | Out-String), ':\\s*(\\d{1,3})%')
  $records += [pscustomobject]@{
    Kind = 'wifi'; Signal = if ($signal.Success) { [int]$signal.Groups[1].Value } else { $null }
  }
}
function Measure-Address($kind, $address) {
  $ping = New-Object System.Net.NetworkInformation.Ping
  $times = @(); $sent = 0
  while ($sent -lt <COUNT> -and -not ($sent -eq 3 -and $times.Count -eq 0)) {
    $sent++
    $reply = try { $ping.Send($address, 1000) } catch { $null }
    if ($reply -and $reply.Status -eq 'Success') { $times += $reply.RoundtripTime }
  }
  $average = if ($times.Count) { [int]($times | Measure-Object -Average).Average } else { $null }
  [pscustomobject]@{
    Kind = $kind; Address = $address; Sent = $sent; Received = $times.Count; Average = $average
  }
}
if ($route -and $route.NextHop -ne '0.0.0.0') {
  $records += Measure-Address 'router' $route.NextHop
}
$records += Measure-Address 'internet' '<HOST>'
$servers = if ($route) {
  (Get-DnsClientServerAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 `
    -ErrorAction SilentlyContinue).ServerAddresses | Select-Object -First 3
}
foreach ($server in $servers) {
  $times = @()
  foreach ($attempt in 1..3) {
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    try {
      $null = Resolve-DnsName -Name '<NAME>' -Type A -Server $server -DnsOnly -NoHostsFile `
        -QuickTimeout -ErrorAction Stop
      $times += [int]$watch.ElapsedMilliseconds
    } catch { break }
  }
  $middle = if ($times.Count) { ($times | Sort-Object)[[math]::Floor($times.Count / 2)] }
  $records += [pscustomobject]@{ Kind = 'dns'; Address = "$server"; Time = $middle }
}
ConvertTo-Json -InputObject $records -Compress
"""
SCRIPT = (
    _SCRIPT.replace("<COUNT>", str(PING_COUNT))
    .replace("<HOST>", PING_HOST)
    .replace("<NAME>", DNS_TEST_NAME)
)


def _number(record: dict[str, object], key: str) -> int | None:
    value = record.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _level(value: int, attention: int, problem: int) -> Status:
    if value >= problem:
        return Status.PROBLEM
    return Status.ATTENTION if value >= attention else Status.OK


def connection_finding(name: str, online: bool) -> Finding:
    return Finding(
        "analysis.network.connection",
        "analysis.network.online" if online else "analysis.network.offline",
        Status.OK if online else Status.PROBLEM,
        {"name": name or "-"},
        reference_key="analysis.network.reference.online",
    )


def signal_finding(signal: int | None) -> Finding:
    label_key = "analysis.network.signal"
    if signal is None:
        return Finding(label_key, _UNREADABLE, Status.UNCHECKED)
    if signal < WIFI_SIGNAL_PROBLEM_PERCENT:
        status = Status.PROBLEM
    else:
        status = Status.ATTENTION if signal < WIFI_SIGNAL_ATTENTION_PERCENT else Status.OK
    return Finding(
        label_key,
        "analysis.network.signal.result",
        status,
        {
            "percent": str(signal),
            "attention": str(WIFI_SIGNAL_ATTENTION_PERCENT),
            "problem": str(WIFI_SIGNAL_PROBLEM_PERCENT),
        },
        reference_key="analysis.reference.low_percent",
    )


def response_finding(record: dict[str, object], attention_ms: int, problem_ms: int) -> Finding:
    """O tempo médio e as perdas até um endereço; conta o pior dos dois."""
    label_key = f"analysis.network.{record['Kind']}"
    address = str(record.get("Address", "-"))
    sent, received = _number(record, "Sent") or 0, _number(record, "Received") or 0
    average = _number(record, "Average")
    if not sent or not received or average is None:
        return Finding(
            label_key, "analysis.network.no_reply", Status.UNCHECKED, {"address": address}
        )
    lost = (sent - received) * 100 // sent
    levels = (
        _level(average, attention_ms, problem_ms),
        _level(lost, NETWORK_LOSS_ATTENTION_PERCENT, NETWORK_LOSS_PROBLEM_PERCENT),
    )
    status = next(
        (level for level in (Status.PROBLEM, Status.ATTENTION) if level in levels), Status.OK
    )
    return Finding(
        label_key,
        "analysis.network.response",
        status,
        {
            "address": address,
            "average": str(average),
            "lost": str(lost),
            "attention": str(attention_ms),
            "problem": str(problem_ms),
            "lost_attention": str(NETWORK_LOSS_ATTENTION_PERCENT),
            "lost_problem": str(NETWORK_LOSS_PROBLEM_PERCENT),
        },
        reference_key="analysis.network.reference.response",
    )


def dns_findings(records: list[dict[str, object]]) -> list[Finding]:
    """Uma linha por servidor DNS. Um que falha só é um problema se nenhum outro responde."""
    if not records:
        return [Finding("analysis.network.dns.label", _UNREADABLE, Status.UNCHECKED)]
    any_answers = any(_number(record, "Time") is not None for record in records)
    findings: list[Finding] = []
    for record in records:
        time = _number(record, "Time")
        values = {"name": str(record.get("Address", "-")), "limit": str(DNS_ATTENTION_MS)}
        if time is None:
            result_key = "analysis.network.dns.failed"
            status = Status.ATTENTION if any_answers else Status.PROBLEM
        else:
            result_key = "analysis.network.dns.result"
            status = Status.ATTENTION if time >= DNS_ATTENTION_MS else Status.OK
            values["time"] = str(time)
        findings.append(
            Finding(
                "analysis.network.dns",
                result_key,
                status,
                values,
                reference_key="analysis.network.reference.dns",
            )
        )
    return findings


def network_analysis(records: list[dict[str, object]] | None) -> Analysis:
    """O relatório da rede; `records` é None quando o Windows não deu os dados."""
    if not records:
        return Analysis((Finding("analysis.network.connection", _UNREADABLE, Status.UNCHECKED),))
    by_kind = {str(record.get("Kind")): record for record in records}
    connection = by_kind.get("connection", {})
    internet = by_kind.get("internet")
    # O Windows pode não conseguir confirmar a Internet (há redes que lho bloqueiam) e ela responder
    replied = internet is not None and bool(_number(internet, "Received"))
    online = connection.get("Online") is True or replied
    first = [connection_finding(str(connection.get("Name", "")), online)]
    if "wifi" in by_kind:
        first.append(signal_finding(_number(by_kind["wifi"], "Signal")))
    if not online:
        return Analysis(tuple(first))
    responses: list[Finding] = []
    if "router" in by_kind:
        responses.append(
            response_finding(
                by_kind["router"], ROUTER_LATENCY_ATTENTION_MS, ROUTER_LATENCY_PROBLEM_MS
            )
        )
    if internet is not None:
        responses.append(
            response_finding(internet, NETWORK_LATENCY_ATTENTION_MS, NETWORK_LATENCY_PROBLEM_MS)
        )
    dns = dns_findings([record for record in records if record.get("Kind") == "dns"])
    return Analysis(grouped(first, responses, dns))


def analyze_network(report: Report) -> Outcome:
    report(Step("analysis.network.step", 0, 0))
    return Outcome(0, 0, analysis=network_analysis(json_records(run_powershell(SCRIPT))))
