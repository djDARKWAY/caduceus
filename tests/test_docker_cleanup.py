import json
from datetime import UTC, datetime, timedelta

import pytest

from caduceus.maintenance.actions import Outcome
from caduceus.maintenance.free_space import docker_cleanup as docker


def test_unused_images_keep_local_recent_and_container_images(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old = (datetime.now(UTC) - timedelta(days=40)).isoformat()
    recent = datetime.now(UTC).isoformat()
    records = [
        {"Id": "sha256:unused", "Size": 100, "Created": old, "RepoDigests": ["image@sha256:a"]},
        {"Id": "sha256:inuse", "Size": 200, "Created": old, "RepoDigests": ["image@sha256:b"]},
        {"Id": "sha256:local", "Size": 300, "Created": old, "RepoDigests": []},
        {"Id": "sha256:recent", "Size": 400, "Created": recent, "RepoDigests": ["image@sha256:c"]},
        {
            "Id": "sha256:tagged",
            "Size": 500,
            "Created": old,
            "RepoDigests": ["image@sha256:d"],
            "Metadata": {"LastTagTime": recent},
        },
    ]
    calls: list[list[str]] = []

    def cli(args: list[str], host: str | None = None, timeout: int = 60) -> str | None:
        assert host == "npipe:////./pipe/docker_engine"
        assert timeout > 0
        calls.append(args)
        match args[:2]:
            case ["image", "ls"]:
                return "\n".join(str(record["Id"]) for record in records)
            case ["container", "ls"]:
                return "stopped-container"
            case ["container", "inspect"]:
                return json.dumps([{"Image": "sha256:inuse"}])
            case ["image", "inspect"]:
                return json.dumps(records)
            case ["image", "rm"]:
                return ""
        return None

    monkeypatch.setattr(docker, "_docker", cli)
    monkeypatch.setattr(docker, "local_host", lambda: "npipe:////./pipe/docker_engine")
    monkeypatch.setattr(docker, "free_bytes", lambda: 10)
    assert docker.estimate_docker_images() == 100
    assert docker.clean_docker_images(lambda _: None).items == 1
    assert [args for args in calls if args[:2] == ["image", "rm"]] == [
        ["image", "rm", "--no-prune", "sha256:unused"]
    ]


def test_build_cache_filters_are_applied_to_estimate_and_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[list[str]] = []

    def cli(args: list[str], _host: str | None = None, _timeout: int = 60) -> str:
        commands.append(args)
        if args[:2] == ["buildx", "inspect"]:
            return "Driver: docker"
        if args[:2] == ["buildx", "du"]:
            return json.dumps({"Size": "123", "Reclaimable": True, "Shared": False})
        return ""

    monkeypatch.setattr(docker, "_docker", cli)
    monkeypatch.setattr(docker, "local_host", lambda: "npipe:////./pipe/docker_engine")
    monkeypatch.setattr(docker, "free_bytes", lambda: 10)
    assert docker.estimate_docker_cache() == 123
    assert not docker.clean_docker_cache(lambda _: None).failures
    for args in (commands[1], commands[3]):
        assert args[2:4] == ["--builder", "default"]
        assert {"until=720h", "type!=exec.cachemount", "inuse=false", "shared=false"} <= set(args)


def test_docker_cleanup_runs_both_parts_even_when_one_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(docker, "estimate_docker_images", lambda: None)
    monkeypatch.setattr(docker, "estimate_docker_cache", lambda: 5)
    monkeypatch.setattr(
        docker, "clean_docker_images", lambda _: Outcome(0, 0, failures=("Docker images",))
    )
    monkeypatch.setattr(docker, "clean_docker_cache", lambda _: Outcome(0, 7))

    outcome = docker.clean_docker(lambda _: None)

    assert docker.estimate_docker() == 5
    assert (outcome.bytes_freed, outcome.failures) == (7, ("Docker images",))


def test_remote_context_is_not_eligible(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "tcp://remote:2376")
    assert docker.local_host() is None
