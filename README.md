# Caduceus

O Caduceus é uma ferramenta de diagnóstico e manutenção para Windows com uma interface interativa no terminal. Permite analisar o estado do PC, identificar problemas e executar tarefas de manutenção a partir de um único menu.

## Requisitos

- Windows 10 ou 11.
- Ligação à Internet para a primeira instalação.
- Uma pasta onde tenhas permissões de escrita para criar o ambiente Python do projeto.

O Caduceus utiliza Python 3.12 ou superior. O `uv` gere o Python e as bibliotecas do projeto, incluindo a instalação de uma versão de Python compatível quando necessário.

## Instalação e arranque automático

### 1. Obter o projeto

Se tiveres o Git instalado, podes clonar o projeto através do PowerShell.

```powershell
git clone https://github.com/djDARKWAY/caduceus.git
cd caduceus
```

Também podes descarregar o ZIP do [repositório](https://github.com/djDARKWAY/caduceus) através de **Code > Download ZIP** e extrair os ficheiros para uma pasta.

### 2. Abrir o Caduceus

Faz duplo clique em `start.cmd` no Explorador de Ficheiros ou utiliza o seguinte comando no PowerShell, na pasta do projeto.

```powershell
.\start.cmd
```

O arranque interativo pede automaticamente privilégios de administrador através da confirmação do Windows (UAC). Aceita o pedido para abrir o Caduceus em modo ADMIN. Se já estiveres num terminal elevado, o arranque prossegue diretamente.

Desde a primeira janela, o arranque usa o mesmo tamanho da aplicação (definido em `config.py`) e fundo preto. No Windows Terminal o tamanho da janela não muda, porque este não o permite.

Em cada arranque, o script prepara automaticamente o ambiente.

1. Verifica se consegue aceder ao PyPI por HTTPS.
2. Consulta a última release estável do Caduceus no GitHub.
3. Procura o `uv` instalado. Se estiver em falta e houver Internet, utiliza o instalador oficial para o colocar na pasta `.uv/` do projeto.
4. Cria o ambiente virtual `.venv/` e obtém uma versão compatível de Python, quando necessário.
5. Instala as bibliotecas em falta, exatamente nas versões registadas no `uv.lock`.
6. Confirma que as bibliotecas do programa podem ser importadas e recupera o ambiente virtual se estiver danificado.
7. Abre o menu. Se existir uma versão mais recente do Caduceus, apresenta um aviso com acesso à página de releases.

As bibliotecas são instaladas no ambiente virtual do projeto. O arranque nunca procura versões mais recentes nem altera o `uv.lock`: a aplicação corre como administrador, por isso só usa as versões que a integração contínua testou. As atualizações das bibliotecas chegam com uma nova versão do Caduceus. Podes fechar e voltar a abrir o Caduceus utilizando sempre o mesmo ficheiro. A primeira instalação pode demorar alguns minutos, dependendo da ligação.

O parâmetro `-PrepareOnly` prepara o ambiente sem abrir a aplicação nem pedir elevação de privilégios.

```powershell
.\start.cmd -PrepareOnly
```

### Funcionamento sem Internet

Se o PyPI estiver inacessível, o script suspende os downloads. O `uv` utiliza o lockfile, as bibliotecas já instaladas e a cache local em modo offline. Se o `uv` estiver indisponível mas o ambiente virtual já existir, o script verifica se a aplicação consegue importar as suas bibliotecas e utiliza esse ambiente.

Se o ambiente estiver incompleto e a cache local for insuficiente, o script apresenta uma mensagem de erro e termina. Liga-te à Internet e volta a executar `start.cmd`.

Caso a ligação falhe durante a instalação, o script tenta recuperar usando os recursos locais.

### Atualizações do Caduceus

Em cada arranque com ligação ao PyPI, o script consulta a [página de releases do GitHub](https://github.com/djDARKWAY/caduceus/releases) através da API do GitHub e compara a última versão estável com a versão local. Se existir uma versão mais recente, o Caduceus apresenta um aviso antes de entrar no menu.

Para atualizar a aplicação, descarrega a versão publicada na página de releases e segue as suas instruções. Para que uma nova versão seja detetada, o projeto deve publicar uma release estável com uma tag no formato `vMAJOR.MINOR.PATCH`, por exemplo `v0.14.0`. Uma tag Git por si só não cria uma release. Se o GitHub estiver inacessível ou não existir uma release acessível, a preparação do ambiente prossegue normalmente.

Se o repositório for privado, o utilizador pode disponibilizar um token de acesso ao GitHub na variável de ambiente `CADUCEUS_GITHUB_TOKEN` da sessão PowerShell, com permissão de leitura de `Contents` no repositório. O script utiliza-o exclusivamente para consultar a API de releases e retira-o do ambiente dos processos filhos. Consulta a [documentação da API de releases](https://docs.github.com/en/rest/releases/releases#get-the-latest-release).

### Recuperação do ambiente virtual

Se as importações falharem mesmo após a sincronização das bibliotecas, o script guarda o ambiente anterior numa pasta `.venv-recovery-*`, recria `.venv/` e valida a nova instalação. Se a recuperação falhar, repõe o ambiente anterior. Uma pasta `.venv-failed-*` pode guardar os ficheiros da tentativa incompleta.

As cópias anteriores são conservadas para eventual recuperação. Depois de confirmar que o programa e as ferramentas de desenvolvimento funcionam, podes eliminar essas pastas. Se utilizavas as ferramentas de desenvolvimento, volta a instalá-las com `uv sync --locked --extra dev`. Se o Windows impedir a recuperação porque o ambiente está em utilização, fecha as outras instâncias da aplicação e executa `start.cmd` novamente.

### Registos de instalação e arranque

Cada arranque cria um ficheiro `startup-*.log` na pasta `%LOCALAPPDATA%\Caduceus\logs`. Podes abrir essa pasta através do Explorador de Ficheiros ou da opção de abrir os registos nas definições do Caduceus.

O registo inclui os resultados da verificação de ligação, da consulta de releases, da instalação e sincronização das bibliotecas, da validação e de eventuais recuperações. O conteúdo é guardado localmente, incluindo os caminhos e as mensagens de diagnóstico das ferramentas.

## Instalação manual do uv (opcional)

O arranque automático já instala o `uv` se necessário. Se quiseres ter o comando `uv` disponível no terminal para desenvolver ou gerir o projeto, segue um destes métodos.

### Método 1. WinGet

Instala o `uv` através do WinGet no PowerShell.

```powershell
winget install --id=astral-sh.uv -e
```

Fecha e volta a abrir o terminal para atualizar o `PATH`. Depois, confirma a versão instalada.

```powershell
uv --version
```

### Método 2. Instalador oficial

A Astral também disponibiliza um instalador autónomo para PowerShell.

```powershell
powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Reabre o terminal e executa `uv --version`. A opção `ExecutionPolicy Bypass` aplica-se ao processo PowerShell que executa o instalador.

Consulta a [documentação oficial de instalação do uv](https://docs.astral.sh/uv/getting-started/installation/) para mais métodos e instruções de atualização.

## Arranque através do terminal

Depois de preparar o ambiente com `start.cmd`, também podes iniciar a aplicação diretamente pelo Python do projeto.

```powershell
.\.venv\Scripts\python.exe -m caduceus
```

Se tiveres o `uv` disponível no `PATH`, podes usá-lo para arrancar a aplicação.

```powershell
uv run --no-sync python -m caduceus
```

Ambos os comandos acionam a preparação automática quando executados a partir da cópia do repositório. A opção `--no-sync` permite que a verificação de Internet do Caduceus ocorra antes de o `uv` tentar sincronizar as bibliotecas. Para preparar uma instalação nova, utiliza `start.cmd`.

## Utilização

- **Análise do PC** — apresenta os valores, limites de referência e estados das verificações, ordenados por gravidade. Permite uma análise individual por área, rápida ou total. Nos relatórios extensos, utiliza as setas para percorrer todas as linhas.
- **Manutenção manual** — disponibiliza ações de limpeza, gestão de aplicações e programas de arranque, desempenho e reparação do Windows e da rede.
- **Definições** — permite consultar e gerir as preferências da aplicação, os relatórios da análise e o registo das ações.

Utiliza as setas do teclado para navegar e Enter para selecionar uma opção. Algumas operações de manutenção exigem privilégios de administrador. A aplicação disponibiliza uma opção para reabrir com esses privilégios e apresenta o pedido de confirmação do Windows.

Durante um carregamento, uma estimativa, uma análise ou a medição dos discos, `Backspace` cancela e regressa ao menu. As limpezas e as restantes ações que alteram o PC não se cancelam, para não ficarem a meio.

### Relatórios e comparação

O Caduceus guarda o último relatório de cada análise em `%LOCALAPPDATA%\Caduceus\last-analyses.json` e compara-o com o seguinte. A análise rápida, a total e a de cada área comparam-se cada uma com a sua anterior. Num relatório da análise:

| Tecla | Ação                                                                            |
| ----- | ------------------------------------------------------------------------------- |
| `D`   | Mostra o que mudou desde a análise anterior, com o valor de antes e o de agora. |
| `E`   | Guarda o relatório numa página HTML e mostra-a no Explorador de Ficheiros.      |
| `X`   | Abre os avisos, para ignorar ou repor cada um.                                  |

A comparação inclui os programas de arranque que apareceram ou saíram. Os valores que variam a cada momento, como a memória em uso ou o tempo de resposta da rede, só contam quando mudam de estado. O que não se conseguiu ler, ou só se lê como administrador, não conta como mudança.

Em **Settings → Analysis reports** podes guardar automaticamente um relatório de cada análise e abrir a pasta `%LOCALAPPDATA%\Caduceus\reports`. Os relatórios ficam só no PC e o Caduceus nunca os apaga. Descrevem o hardware e os programas, por isso revê-os antes de os partilhar.

### Análise da rede

Mostra a ligação em uso, o sinal do Wi-Fi, o tempo de resposta e as perdas até ao router e à Internet, e o tempo de cada servidor DNS. Para medir, envia alguns `ping` ao router e a `1.1.1.1` (Cloudflare) e pergunta aos servidores DNS configurados por `www.msftconnecttest.com`, o nome que o próprio Windows usa para testar a ligação. Os endereços e os limites estão no `config.py`.

### Reparação

Em **Manual Maintenance → Repair**:

- **Repair Windows files** corre `DISM /RestoreHealth` e depois `sfc /scannow`, e diz se havia ficheiros danificados e se ficaram reparados. Pode demorar 30 minutos ou mais, não se cancela a meio e exige administrador.
- **Clear the DNS cache** esvazia a cache de DNS do Windows.
- **Reset the network** repõe o Winsock e o TCP/IP. Apaga os endereços IP e os DNS definidos à mão, pode obrigar a configurar de novo VPN e proxies, e só fica completa depois de reiniciar. Exige administrador e o modo seguro desligado.

### Limpeza do disco

Em **Manual Maintenance → Disk Cleanup**, utiliza as setas para navegar e as seguintes teclas para preparar a limpeza:

| Tecla       | Ação                                                                                         |
| ----------- | -------------------------------------------------------------------------------------------- |
| `Space`     | Marca ou desmarca a opção ou linha selecionada.                                              |
| `A`         | Alterna entre marcar todas as linhas disponíveis e desmarcá-las.                             |
| `Enter`     | Abre uma lista. Nas listas de seleção, guarda as linhas escolhidas e regressa ao menu.       |
| `V`         | Apresenta a pré-visualização dos elementos elegíveis, quando disponível.                     |
| `Backspace` | Regressa ao menu anterior. Cancela as alterações ainda por aceitar dentro de uma lista.      |
| `Enter`     | Em **Clean Selected**, apresenta a confirmação de todas as escolhas. Confirma para executar. |

Podes combinar várias limpezas e escolher individualmente os navegadores, as aplicações, os projetos `node_modules`, os grupos de duplicados e outras linhas dos submenus. O valor apresentado em **Clean Selected** é a soma estimada das opções marcadas. Um `?` indica que existem operações cujo ganho não foi possível estimar. O espaço efetivamente recuperado depende dos ficheiros em uso, de dados partilhados e de alterações posteriores à análise.

**Aplicações e navegadores adicionais.** As limpezas procuram caminhos conhecidos de caches regeneráveis e registos antigos do EA App, Battle.net, GOG Galaxy, Riot Client, Rockstar Games Launcher, DaVinci Resolve, CapCut, After Effects, Blender, Tor Browser, LibreWolf, Waterfox, Arc, Autodesk, SketchUp e Affinity. As aplicações em execução são ignoradas. São preservados os jogos, projetos, gravações, exportações, bases de dados de projetos, autosaves, licenças, perfis, cookies, palavras-passe e armazenamento offline. No DaVinci Resolve e Autodesk são considerados apenas registos conhecidos. Os caminhos personalizados de renderização e de projetos ficam fora da limpeza. Também se limpam as caches ou os registos do Google Earth, dos suplementos do Office, do Clipchamp, do novo Outlook, do Claude, do MongoDB Compass e do xrevive, e os registos do ASUS Armoury Crate. Consulta a documentação de [cache do After Effects](https://helpx.adobe.com/after-effects/desktop/memory-storage-performance/memory-and-storage/memory-storage1.html) e [diretórios do Blender](https://docs.blender.org/manual/en/latest/advanced/blender_directory_layout.html).

**O que foi junto.** **Clean Windows temp and caches** reúne os temporários, os registos, os despejos de falhas e as caches do sistema, incluindo as atualizações descarregadas pela NVIDIA App e pelo Logitech G HUB. **Clean app and browser caches** abre uma só lista, onde se escolhe cada navegador e aplicação. As caches de programação incluem também as versões do Gradle, os arquivos dos JDK e os registos que o Gradle deixa, o Android Studio, os runtimes do Codex, os binários do MongoDB, a base de dados do IntelliSense do C/C++ e as caches do DotSlash, do SonarQube e do Expo.

**Caches sem nome na lista.** Além das aplicações nomeadas, a lista reconhece pela estrutura das pastas qualquer aplicação Chromium, Electron ou WebView2 (saem as caches, os registos `.log` e os relatórios de falhas; os dados e as definições ficam) e os jogos Unreal (registos, despejos e caches de shaders; os jogos gravados e as definições ficam) e Unity (`Player.log`). Os pacotes da Microsoft ficam de fora. Também se limpam os shaders, registos e despejos do Steam, os registos do VS Code e do OBS Studio, as capas do VLC, os registos do Minecraft, as caches de cálculo e de shaders da NVIDIA, da AMD e da Intel, as miniaturas do Explorador, a cache do Java e, nas de programação, as do SDK do Android, do Prisma, do Corepack, do Deno, do electron-builder, do TypeScript e do analisador do Dart.

**Versões antigas.** A lista das aplicações tem uma linha com as versões que já foram substituídas: nas aplicações instaladas com o Squirrel (Discord, GitHub Desktop, Postman, MongoDB Compass, entre outras) fica a mais recente, no Opera ficam a instalada e as mais novas, e no Ubisoft Connect ficam as duas mais recentes, a instalada e a que ainda possa estar por aplicar. Cada versão antiga apaga-se inteira ou nada, e as aplicações abertas são ignoradas. Na linha dos instaladores de atualizações saem também os pacotes `.nupkg` do Squirrel, pelo que a atualização seguinte pode descarregar a aplicação toda.

**Caches caras de repor.** As linhas do Maven, do Hugging Face, do PyTorch e do Conan só saem quando são escolhidas (ou com a tecla `A`, que marca todas). Voltar a descarregar os modelos pode demorar muito, e o que foi instalado ou compilado localmente no Maven e no Conan não se volta a obter.

**Dados que parecem caches.** Ficam de fora as pastas que um programa chama cache mas que guardam trabalho ou escolhas do utilizador: as análises e os stems do rekordbox e do VirtualDJ, os ícones das instâncias do Modrinth, os shaders `transferable` do Cemu, os ficheiros por gravar do Notepad++, do Sublime Text e do Audacity, e os ficheiros recebidos no WeChat, no Viber e no WhatsApp. Os registos de ligações do AnyDesk e do TeamViewer também ficam, porque mostram quem acedeu ao PC. Da cache do Dropbox só sai o que lá está há mais de três dias.

**Cópias do TLauncher.** A linha **Minecraft backups (TLauncher)** apaga as cópias de segurança de mundos e modpacks em `.minecraft\backup`. Não se voltam a gerar: depois de apagadas, não há como recuperar um mundo a partir delas. Os mundos em uso não são tocados.

**Android.** **Clean Android emulators and NDK** lista os emuladores e as versões do NDK, com o tamanho e a data da última alteração. Nada vem marcado, há sempre confirmação e nunca entra em **FAST CLEANUPS** nem em **ALL CLEANUPS**. Um emulador apagado perde as apps e os dados. Um projeto preso a uma versão do NDK apagada volta a descarregá-la. O que está em uso fica inteiro.

**Ficheiros duplicados.** A procura abrange as pastas pessoais locais do Windows (Ambiente de Trabalho, Documentos, Transferências, Imagens, Vídeos e Música) e só considera fotografias, vídeos, música, documentos, arquivos comprimidos, imagens de disco e instaladores MSI. Dois ficheiros só são duplicados se tiverem o mesmo nome (ignorando marcas de cópia como `(1)` ou `- Cópia`) e o mesmo conteúdo, verificado por SHA-256. Dados de programas e de jogos, presets e código ficam de fora, porque se repetem de propósito. A limpeza conserva o ficheiro sem marca de cópia, mostra os caminhos de todos e compara os ficheiros byte a byte antes de eliminar as cópias. A tecla `V` permite verificar as cópias a eliminar. Ficheiros em utilização, links físicos, pontos de reanálise, ficheiros com outros streams de dados, pastas de projetos reconhecíveis e pastas sincronizadas detetáveis são ignorados. A eliminação é permanente.

**Docker.** Uma só opção limpa as imagens sem uso e a cache de compilação. As imagens elegíveis pertencem ao Docker local, têm um digest de registo, mais de 30 dias desde a criação e nenhuma referência de um contentor, incluindo os parados. Quando disponível, é também verificada a data da última atribuição de tag. Imagens exclusivamente locais são preservadas. O Docker não expõe uma data fiável de última utilização das imagens. A limpeza de cache de compilação utiliza os filtros oficiais do Buildx para preservar os registos utilizados nos últimos 30 dias, os que estão em utilização, os partilhados e os cache mounts. Contentores e volumes são preservados. Os tamanhos lógicos das camadas podem sobrepor-se e o disco virtual do Docker Desktop pode manter a sua dimensão após a limpeza. Consulta [Docker pruning](https://docs.docker.com/engine/manage-resources/pruning/) e [Buildx prune](https://docs.docker.com/reference/cli/docker/buildx/prune/).

**Restos de aplicações.** A lista junta dois tipos de restos. O primeiro são caches e registos descartáveis de aplicações suportadas com evidência de desinstalação, pasta de instalação em falta e ausência de outra instalação registada da mesma família. O segundo são pastas inteiras de fabricantes e aplicações conhecidos (Epic, Electronic Arts, Rockstar, Piriform, Razer, Ubisoft, antivírus, JetBrains, TikTok LIVE Studio, Hydra, ClickUp, Antigravity, Thunderstore, Overwolf, Amazon Games, Oxygen XML, Discord, Slack, Zoom, Spotify, Notion, Figma, OBS Studio e outros) sem nenhum programa registado, aplicação da Store, serviço ou processo correspondente. Estas procuram-se nas raízes dos discos, em `Program Files`, `ProgramData` e `AppData`, e nunca nos Documentos. Podem conter definições, jogos gravados ou jogos instalados pelo lançador removido, por isso confirma o caminho antes de apagar. Uma pasta desconhecida é sempre preservada.

**Pastas sem programa instalado.** **Folders with no installed app** lista as pastas do primeiro nível de `AppData\Local` e `AppData\Roaming` que nada no PC reconhece (programas registados e da Store, executáveis instalados, serviços, processos, atalhos e o `PATH`) e sem alterações há 30 dias. Isso não prova que sejam restos, por isso nada vem marcado e cada linha mostra o tamanho, a última alteração e se guarda jogos gravados, bases de dados ou programas. O que escolheres vai para a Reciclagem (o espaço só se liberta quando a esvaziares) e volta a ser verificado antes. Ficam de fora o `LocalLow`, onde muitos jogos gravam, as pastas do Windows e as ferramentas instaladas com um ambiente Python.

**Pastas vazias.** A procura abrange os discos fixos, incluindo `Program Files` e `ProgramData`, e as pastas pessoais. De uma cadeia de pastas que só contém pastas vazias é apresentada apenas a de cima, e a limpeza apaga-a com o que tem dentro, desde que continue tudo vazio. No `AppData` e nas pastas do perfil começadas por ponto procura-se a qualquer profundidade, só nas vazias há 30 dias, com uma linha por aplicação. Algum programa pode contar com uma dessas pastas; a maioria volta a criá-la. Ficam de fora o Windows, os perfis de outros utilizadores, os projetos e repositórios reconhecíveis, as pastas dos programas (com executáveis), as pastas ocultas e, dentro de `Program Files` e `ProgramData`, o que está dentro de um programa instalado.

### Memória e processos

Em **Manual Maintenance → Performance → Free memory and processes** podes marcar a memória em standby (só como administrador) e os programas bloqueados ou a correr em segundo plano sem janela, com a memória, o CPU e o GPU de cada um. Nada vem marcado e há sempre uma confirmação, porque os programas são fechados à força e perde-se o que não estiver guardado. Ficam de fora os processos do Windows e dos serviços, o explorador, as consolas, o software de segurança, o próprio Caduceus, os programas com janela aberta e o que estes lançaram.

## Desenvolvimento

Com o `uv` instalado e disponível no `PATH`, instala as dependências adicionais de desenvolvimento a partir do lockfile.

```powershell
uv sync --locked --extra dev
```

### Verificações

```powershell
uv run --no-sync pytest
uv run --no-sync ruff check
uv run --no-sync ruff format --check
uv run --no-sync mypy
uv run --no-sync vulture
uv run --no-sync pip-audit --skip-editable
```

Para verificar a formatação de Markdown e JSON utiliza o npm, com Node.js instalado.

```powershell
npm ci
npm run format:check
```

O `pyproject.toml` declara as dependências Python. O `uv.lock` regista as versões resolvidas para que outros ambientes possam reproduzir a instalação. O arranque automático utiliza `uv sync --locked`, que instala essas versões e falha se o `uv.lock` não corresponder ao `pyproject.toml`. Para atualizar as bibliotecas, corre `uv lock --upgrade`, repete as verificações e guarda o `uv.lock` no repositório. Consulta [Locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/) para mais detalhes sobre este comportamento.

### Integração contínua

O workflow [.github/workflows/ci.yml](.github/workflows/ci.yml) executa automaticamente as verificações em Windows com Python 3.12 e 3.13 em cada push ou pull request. A instalação utiliza as versões do `uv.lock`. São executados os testes, o Ruff, o mypy, o vulture, o pip-audit, a verificação de formatação com Prettier e a validação da sintaxe do script de arranque.

Os resultados podem ser consultados no separador [Actions do repositório](https://github.com/djDARKWAY/caduceus/actions), que também permite iniciar o workflow manualmente.

## Resolução de problemas

| Problema                                                   | Solução                                                                                                                                                                           |
| ---------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| O comando `uv` não é encontrado.                           | Utiliza `start.cmd` para instalar o uv localmente ou segue a instalação manual e reabre o terminal.                                                                               |
| O primeiro arranque falha sem Internet.                    | Estabelece ligação à Internet e executa `start.cmd` novamente.                                                                                                                    |
| A verificação de Internet falha apesar de teres ligação.   | Confirma o acesso HTTPS a `pypi.org`, incluindo eventuais regras de proxy ou firewall. A instalação do uv e do Python também pode necessitar de acesso a `astral.sh` e ao GitHub. |
| Faltam bibliotecas ou surgiu um erro durante a instalação. | Executa `start.cmd -PrepareOnly` com ligação à Internet para sincronizar ou recuperar o ambiente. Consulta o último `startup-*.log` para detalhes.                                |
| Uma ação necessita de permissões de administrador.         | Utiliza a opção de reiniciar o Caduceus como administrador no menu da aplicação.                                                                                                  |

## Estrutura do repositório

```text
caduceus/
├── start.cmd         # Arranque por duplo clique ou terminal
├── start.ps1         # Preparação e lançamento do ambiente
├── .github/workflows/ci.yml  # Verificações automáticas no GitHub
├── pyproject.toml    # Metadados e dependências Python
├── uv.lock           # Versões resolvidas das dependências
├── src/caduceus/     # Código da aplicação
│   ├── analysis/    # Diagnóstico do PC
│   ├── controllers/ # Navegação e lógica do menu
│   ├── maintenance/ # Ações de manutenção
│   └── ui/          # Interface e traduções
└── tests/           # Testes automatizados
```

**Juntar um programa às limpezas.** Cada programa é uma entrada `Software` em `src/caduceus/maintenance/free_space/catalog/`, no ficheiro das aplicações (`apps.py`), dos navegadores (`browsers.py`) ou da programação (`developer.py`), com o nome mostrado, os locais e os processos que têm de estar fechados.
