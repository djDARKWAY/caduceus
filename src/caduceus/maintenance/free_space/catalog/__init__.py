"""
Catálogo do que se limpa por programa

Cada programa é uma entrada em `apps.py`, `browsers.py` ou `developer.py`: o nome mostrado, os
locais e os processos que têm de estar fechados. As limpezas com lógica própria (versões antigas,
extensões do VS Code, caches reconhecidas pela estrutura) não passam por aqui.
"""

from caduceus.maintenance.free_space.catalog import apps, browsers, developer


def software_names() -> dict[str, str]:
    """O texto de cada programa do catálogo, pela chave da sua linha."""
    return {
        program.label_key: program.name
        for program in (*apps.SOFTWARE, *browsers.SOFTWARE, *developer.SOFTWARE)
    }
