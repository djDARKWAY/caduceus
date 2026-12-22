"""
Modelo dos menus

Os tipos com que os menus se descrevem: o `Menu`, a `MenuItem` (o que cada opção faz e mostra) e
o que uma opção exige de administrador. Só dados, sem lógica de navegação.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from caduceus.controllers.keys import Key
from caduceus.maintenance.actions import Action, Estimator


class AdminNeed(Enum):
    """Quanto da opção exige administrador; o valor é a chave do texto do aviso."""

    SOME = "admin.some"
    ALL = "admin.all"


class Percent(int):
    """Uma célula de uma tabela que se mostra como percentagem (e se ordena como número)."""


@dataclass(frozen=True)
class Shortcut:
    """Um atalho do relatório de uma opção: carregar a tecla leva logo a outro menu, descrito pelas
    chaves das opções que se escolheriam a partir do menu principal. `key_label` e `label_key` são o
    que a linha de teclas mostra."""

    key: Key
    key_label: str
    label_key: str
    path: tuple[str, ...]


# Sem submenu, ação nem quits, a opção ainda não tem ecrã e mostra um aviso.
# `admin` diz se (parte d)a opção só funciona como administrador; `risky`, as ações que o
# Modo seguro bloqueia; `confirm_key`, as que só correm depois de o utilizador confirmar o aviso
# com esse texto; `estimate`, o que calcula quanto a ação deve libertar (para a tabela do menu);
# `always_estimate`, a estimativa que outras ações mudam e por isso se recalcula sempre;
# `setting`, o nome da definição cujo estado a opção mostra (e que o seu submenu muda); `choice`, a
# definição e o valor que a opção grava ao ser escolhida (volta ao menu anterior);
# `runs_all`, a opção que corre todas as
# ações do menu que o Modo seguro deixa correr; `state`, o estado atual, mostrado ao lado do
# nome (ligado ou desligado). `label`, `description_values` e `cells` são para as
# opções que se criam ao abrir o menu: o nome (em vez de `label_key`), os valores que completam o
# texto da descrição e as colunas da tabela (um número é uma memória em bytes, um texto é a chave
# de um texto traduzido, e None é «não se sabe»); `submenu_loader`, o que cria o submenu ao entrar
# nele; `instant`, as ações que voltam logo ao menu quando não têm resultados a mostrar;
# `refreshes_menu`, as ações que mudam a lista (por exemplo, desinstalar), que volta a criar-se
# quando o utilizador sai do resultado; `unavailable`, a opção que não se aplica ao que o menu
# descreve (esbatida e saltada pelo cursor, mas sempre visível); `value`, o valor atual da opção
# (a chave do texto traduzido), mostrado ao lado do nome quando a opção troca entre valores;
# `shortcuts`, as teclas que, no relatório da opção, levam logo a outros menus; `seconds`, a duração
# aproximada da ação, que as opções que correm tudo somam e mostram.
@dataclass(frozen=True)
class MenuItem:
    label_key: str
    submenu: "Menu | None" = None
    action: Action | None = None
    quits: bool = False
    description_key: str | None = None
    admin: AdminNeed | None = None
    risky: bool = False
    confirm_key: str | None = None
    estimate: Estimator | None = None
    always_estimate: bool = False
    setting: str | None = None
    choice: tuple[str, bool] | None = None
    runs_all: bool = False
    skips_slow: bool = False  # `runs_all` sem as ações lentas ou arriscadas
    slow: bool = False  # ação demorada, que a versão rápida de `runs_all` salta
    state: Callable[[], bool] | None = None
    only_without_admin: bool = False  # só faz sentido sem administrador (fica esbatida com ele)
    label: str | None = None
    description_values: Mapping[str, str] = field(default_factory=dict)
    cells: tuple[int | str | date | None, ...] = ()
    submenu_loader: Callable[[], "Menu"] | None = None
    instant: bool = False
    refreshes_menu: bool = False
    unavailable: bool = False
    value: Callable[[], str] | None = None
    shortcuts: tuple[Shortcut, ...] = ()
    seconds: int = 0
    preview: Callable[[], "Menu"] | None = None  # o que a tecla V abre: o que a ação apagaria
    opens: Callable[[], "Menu"] | None = None  # o menu que se abre quando a ação termina bem
    read_only: bool = False  # a ação não muda nada no PC, por isso não vai para o registo


# `columns` são os títulos (a chave do texto) e a largura das colunas das células das opções,
# quando o menu é uma tabela; `name_width`, a largura da coluna do nome, se não for a habitual;
# `title`, o título criado ao abrir o menu (por exemplo, o nome de um programa), em vez de
# `title_key`; `unavailable_key`, o texto que explica porque há opções esbatidas; `batch`, nos menus
# em que se marcam várias linhas, o que cria a opção que corre sobre as marcadas
@dataclass(frozen=True)
class Menu:
    title_key: str
    items: tuple[MenuItem, ...]
    columns: tuple[tuple[str, int], ...] = ()
    name_width: int | None = None
    name_key: str = "table.program"
    cells_are_estimates: bool = True
    title: str | None = None
    unavailable_key: str = "blocked.unavailable"
    batch: Callable[[Sequence[MenuItem]], MenuItem] | None = None
    defer_submenu_batches: bool = False  # as escolhas nos submenus juntam-se à seleção deste menu
    batch_hint: str = "hint.delete"  # o que o ENTER faz às linhas marcadas


def item_label(texts: Mapping[str, str], item: MenuItem) -> str:
    return item.label if item.label is not None else texts.get(item.label_key, item.label_key)


def is_analysis(item: MenuItem) -> bool:
    """Se a opção é da Análise do PC: só lê, e o relatório tem avisos, comparação e exportação."""
    return item.label_key.startswith("analysis.")


def menu_title(texts: Mapping[str, str], menu: Menu) -> str:
    return menu.title if menu.title is not None else texts[menu.title_key]
