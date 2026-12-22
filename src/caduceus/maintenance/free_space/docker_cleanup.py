"""Limpeza de recursos descartáveis do Docker local, através da CLI oficial."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta

from caduceus.maintenance.actions import Outcome, Report, Row, Step
from caduceus.maintenance.cancellation import run_process
from caduceus.maintenance.free_space.run_all import run_all
from caduceus.maintenance.system_tool import free_bytes

_DAYS = 30
_FILTERS = (
    "--filter",
    f"until={_DAYS * 24}h",
    "--filter",
    "type!=exec.cachemount",
    "--filter",
    "inuse=false",
    "--filter",
    "shared=false",
)


def _docker(arguments: list[str], host: str | None = None, timeout: int = 20) -> str | None:
    executable = shutil.which("docker.exe")
    if not executable:
        return None
    environment = os.environ.copy()
    if host:
        for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "BUILDX_BUILDER"):
            environment.pop(key, None)
    try:
        result = run_process(
            [executable, *(["--host", host] if host else []), *arguments],
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def local_host() -> str | None:
    # O Docker pode apontar para outro computador. Só aceitamos pipes locais do Windows.
    if os.environ.get("DOCKER_CONTEXT"):
        host = _docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
    else:
        host = os.environ.get("DOCKER_HOST") or _docker(
            ["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]
        )
    return host if host and host.casefold().startswith("npipe:////./pipe/") else None


def _objects(output: str | None) -> list[dict[str, object]] | None:
    if output is None:
        return None
    try:
        data = json.loads(output)
    except ValueError:
        return None
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        return None
    return data


def _date(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def unused_images(host: str) -> list[tuple[str, int]] | None:
    ids = _docker(["image", "ls", "--all", "--no-trunc", "--quiet"], host)
    if ids is None:
        return None
    image_ids = list(dict.fromkeys(ids.splitlines()))
    if not image_ids:
        return []
    containers = _docker(["container", "ls", "--all", "--quiet"], host)
    if containers is None:
        return None
    used: set[str] = set()
    if containers:
        container_ids = containers.splitlines()
        inspected = _objects(_docker(["container", "inspect", *container_ids], host))
        if inspected is None or len(inspected) != len(container_ids):
            return None
        for item in inspected:
            identity = item.get("Image")
            if not isinstance(identity, str) or not identity.startswith("sha256:"):
                return None
            used.add(identity)
    records = _objects(_docker(["image", "inspect", *image_ids], host))
    if records is None or len(records) != len(image_ids):
        return None
    cutoff = datetime.now(UTC) - timedelta(days=_DAYS)
    found = []
    for image in records:
        identity, size = image.get("Id"), image.get("Size")
        created = _date(image.get("Created"))
        metadata = image.get("Metadata")
        tagged = _date(metadata.get("LastTagTime")) if isinstance(metadata, dict) else None
        # As imagens locais sem digest podem ser a única cópia de uma compilação ou commit.
        if (
            isinstance(identity, str)
            and identity.startswith("sha256:")
            and identity not in used
            and isinstance(size, int)
            and size >= 0
            and image.get("RepoDigests")
            and created is not None
            and created < cutoff
            and (tagged is None or tagged < cutoff)
        ):
            found.append((identity, size))
    return found


def _local_builder(host: str) -> bool:
    result = _docker(["buildx", "inspect", "default"], host)
    return result is not None and any(
        line.split() == ["Driver:", "docker"] for line in result.splitlines()
    )


def estimate_docker_images() -> int | None:
    host = local_host()
    images = unused_images(host) if host else None
    return sum(size for _, size in images) if images is not None else None


def estimate_docker_cache() -> int | None:
    host = local_host()
    if not host or not _local_builder(host):
        return None
    output = _docker(["buildx", "du", "--builder", "default", *_FILTERS, "--format=json"], host)
    if output is None:
        return None
    try:
        records = [json.loads(line) for line in output.splitlines()]
        return sum(
            int(record["Size"])
            for record in records
            if record.get("Reclaimable") and not record.get("Shared")
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def clean_docker_images(report: Report) -> Outcome:
    host = local_host()
    images = unused_images(host) if host else None
    if host is None or images is None:
        return Outcome(0, 0, failures=("Docker images",))
    before = free_bytes()
    failures: list[str] = []
    removed = 0
    for index, (identity, _) in enumerate(images):
        report(Step("cleanup.cleaning.step", index, len(images), {"path": identity}))
        # Sem force e sem apagar imagens-pai; o daemon volta a verificar as referências.
        if _docker(["image", "rm", "--no-prune", identity], host, 600) is None:
            failures.append(identity)
        else:
            removed += 1
    return Outcome(removed, max(0, free_bytes() - before), tuple(failures))


def clean_docker_cache(report: Report) -> Outcome:
    host = local_host()
    if not host or not _local_builder(host):
        return Outcome(0, 0, failures=("Docker build cache",))
    report(Step("cleanup.cleaning.step", 0, 0, {"path": "Docker build cache"}))
    before = free_bytes()
    result = _docker(["buildx", "prune", "--builder", "default", *_FILTERS, "--force"], host, 600)
    freed = max(0, free_bytes() - before)
    return Outcome(
        0,
        freed,
        ("Docker build cache",) if result is None else (),
        rows=(Row("cleanup.docker.cache", None, freed),),
    )


def estimate_docker() -> int | None:
    sizes = (estimate_docker_images(), estimate_docker_cache())
    known = [size for size in sizes if size is not None]
    return sum(known) if known else None


def clean_docker(report: Report) -> Outcome:
    stages = (
        ("cleanup.docker.images", False, clean_docker_images),
        ("cleanup.docker.cache", False, clean_docker_cache),
    )
    return run_all(stages)(report)
