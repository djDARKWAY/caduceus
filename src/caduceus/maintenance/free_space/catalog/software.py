"""
Programas do catálogo

O que se descreve de cada programa que o Caduceus sabe limpar, e os atalhos com que se escrevem os
seus locais.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from caduceus.config import LOG_MIN_AGE_HOURS
from caduceus.maintenance.free_space.cleaner import Location


@dataclass(frozen=True)
class Software:
    """Um programa do catálogo.

    A `label_key` identifica a sua linha na lista e o `name` é o texto mostrado (um ficheiro de
    idioma pode traduzi-lo com a mesma chave). Os locais não levam chave nem processos: são os do
    programa. `processes` são os que têm de estar fechados para se limpar, e `uninstall_name` é o
    nome com que aparece instalado no Windows, para lhe procurar restos depois de desinstalado.
    """

    label_key: str
    name: str
    locations: tuple[Location, ...]
    processes: tuple[str, ...] = ()
    uninstall_name: str = ""


def locations_of(programs: Sequence[Software]) -> tuple[Location, ...]:
    """Os locais de todos os programas, cada um com a chave e os processos do seu."""
    return tuple(
        replace(location, label_key=program.label_key, processes=program.processes)
        for program in programs
        for location in program.locations
    )


def folders(root: str, *names: str, whole: bool = False) -> tuple[Location, ...]:
    """Um local por cada pasta de `names` dentro de `root`."""
    return tuple(Location(rf"{root}\{name}", whole=whole) for name in names)


def web_cache(profile: str) -> tuple[Location, ...]:
    """As caches que uma aplicação baseada no Chromium guarda num perfil."""
    # A `Code Cache` já inclui a `Code Cache\js`
    return folders(profile, "Cache", "Code Cache", "GPUCache")


def logs(root: str, pattern: str = "*.log") -> Location:
    """Os registos de uma pasta, só os que já têm um dia."""
    return Location(root, pattern=pattern, files_only=True, min_age_hours=LOG_MIN_AGE_HOURS)
