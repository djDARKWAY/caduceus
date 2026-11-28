"""
Configuração

Valores globais ou de alteração frequente do Caduceus.
"""

# ==============================================================================
# 1. LANGUAGE
# ==============================================================================
DEFAULT_LANGUAGE  = "en"  # idioma de arranque (nome do ficheiro em locales/)
FALLBACK_LANGUAGE = "en"  # idioma que completa as traduções a que falte um texto

# ==============================================================================
# 2. UI
# ==============================================================================
SELECTED_STYLE = "black on white"  # opção selecionada no menu (cores explícitas, não "reverse")
DETAIL_STYLE   = "dim"      # estilo do texto de descrição, à direita do menu
MENU_WIDTH     = 32         # largura mínima da coluna das opções, em colunas (o seletor ocupa-a)
DETAIL_GAP     = 6          # colunas de espaço entre o menu e a descrição
DETAIL_WIDTH   = 62         # largura máxima da descrição, em colunas
PROGRESS_WIDTH = 40         # largura da barra de progresso, em colunas
PROGRESS_REFRESH_SECONDS = 0.1  # intervalo mínimo entre redesenhos da barra de progresso
CONFIRM_WIDTH  = 90         # largura do quadro de confirmação, em colunas
TABLE_MAX_ROWS = 10         # linhas da tabela visíveis de cada vez (as outras deslocam-se)
MAX_LISTED_PLACES = 3       # locais listados num aviso do resultado (os restantes são contados)

# ==============================================================================
# 3. WINDOW
# ==============================================================================
WINDOW_COLUMNS = 132        # largura fixa da janela da consola, em colunas
WINDOW_LINES   = 34         # altura fixa da janela da consola, em linhas

# ==============================================================================
# 4. SETTINGS
# ==============================================================================
SETTINGS_FOLDER = "Caduceus"       # pasta, dentro de %LOCALAPPDATA%, onde ficam as definições
SETTINGS_FILE   = "settings.json"  # ficheiro das definições guardadas

# ==============================================================================
# 5. CLEANUP
# ==============================================================================
CLEANUP_MIN_AGE_HOURS = 1   # idade mínima dos ficheiros removidos pelo motor de limpeza
LOG_MIN_AGE_HOURS     = 24  # registos de diagnóstico do Windows

# ==============================================================================
# 6. STARTUP
# ==============================================================================
STARTUP_MEDIUM_IMPACT_MB  = 100  # a partir desta memória em uso, o impacto é médio
STARTUP_HIGH_IMPACT_MB    = 300  # a partir desta memória em uso, o impacto é alto

# ==============================================================================
# 7. EXTERNAL TOOLS
# ==============================================================================
POWERSHELL_TIMEOUT_SECONDS = 60   # tempo máximo de uma consulta ao PowerShell
WINGET_TIMEOUT_SECONDS     = 120  # tempo máximo da lista de atualizações do winget
WINGET_CACHE_SECONDS       = 120  # durante quanto tempo se reaproveita a última lista do winget
EXPLORER_EXE              = "explorer.exe"  # executável da shell, dentro de %WINDIR%

# ==============================================================================
# 8. ANALYSIS
# ==============================================================================
DISK_FREE_ATTENTION_PERCENT  = 20    # abaixo deste espaço livre, a unidade pede atenção
DISK_FREE_PROBLEM_PERCENT    = 10    # abaixo deste, o espaço livre é um problema
CLEANUP_GAIN_ATTENTION_MB    = 1024  # a partir deste ganho estimado, a análise sugere limpar
STARTUP_MANY_PROGRAMS        = 10    # a partir de tantos programas de arranque, pede atenção
MEMORY_USE_ATTENTION_PERCENT = 80    # a partir desta memória em uso, pede atenção
MEMORY_USE_PROBLEM_PERCENT   = 90    # a partir desta, a memória em uso é um problema
UPTIME_ATTENTION_DAYS        = 7     # a partir de tantos dias sem reiniciar, pede atenção
