import re
from pathlib import Path

from caduceus.maintenance.free_space.catalog import software_names

README = Path(__file__).parents[1] / "README.md"

# Os que no README não aparecem pelo começo do nome do catálogo
README_NAMES = {
    "category.app_itunes": "iTunes",
    "category.app_office": "Office add-ins",
    "category.jetbrains_cache": "JetBrains IDEs",
}
NOT_PROGRAMS = {"category.app_update_leftovers"}


def _listed_software() -> set[str]:
    """Os nomes da secção "Supported software", um por um."""
    section = README.read_text(encoding="utf-8").split("\n## Supported software\n")[1]
    groups = section.split("\n## ")[0].split("\n### ", 1)[1]
    names: set[str] = set()
    for line in groups.splitlines():
        if not line or line.startswith("#"):
            continue
        entries = re.sub(r"^- \*\*.+?\*\*: | \(.*?\)|\.$", "", line)
        names.update(entries.split(", "))
    return names


def _is_listed(name: str, listed: set[str]) -> bool:
    # O README diz só o programa: «Discord» cobre «Discord cache»
    return any(name == entry or name.startswith(f"{entry} ") for entry in listed)


def test_every_catalog_program_is_listed_in_the_readme() -> None:
    listed = _listed_software()

    missing = [
        name
        for key, name in software_names().items()
        if key not in NOT_PROGRAMS and not _is_listed(README_NAMES.get(key, name), listed)
    ]

    assert not missing, f"Falta acrescentar a 'Supported software' no README.md: {missing}"
