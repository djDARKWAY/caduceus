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
LOGS_FOLDER     = "logs"           # pasta, ao lado das definições, do registo de ações
REPORTS_FOLDER  = "reports"        # pasta, ao lado das definições, dos relatórios da análise
DURATIONS_FILE  = "durations.json" # ficheiro com o tempo que as limpezas demoraram
IGNORED_WARNINGS_FILE = "ignored-warnings.json"  # ficheiro com os avisos da análise ignorados
LAST_ANALYSES_FILE    = "last-analyses.json"     # ficheiro com o último relatório de cada análise

# ==============================================================================
# 5. CLEANUP
# ==============================================================================
CLEANUP_MIN_AGE_HOURS = 1   # idade mínima dos ficheiros removidos pelo motor de limpeza
LOG_MIN_AGE_HOURS     = 24  # registos de diagnóstico do Windows
DURATION_SAMPLES       = 5  # execuções de cada limpeza de que se guarda a duração
NODE_MODULES_IDLE_DAYS = 90 # sem alterações há tantos dias, o projeto conta como parado
APP_DATA_EMPTY_MIN_AGE_DAYS = 30 # uma pasta vazia de uma aplicação mais recente do que isto fica
UNKNOWN_FOLDER_MIN_AGE_DAYS = 30 # sem alterações há menos, uma pasta sem programa não se propõe

# ==============================================================================
# 6. STARTUP
# ==============================================================================
STARTUP_MEDIUM_IMPACT_MB  = 100  # a partir desta memória em uso, o impacto é médio
STARTUP_HIGH_IMPACT_MB    = 300  # a partir desta memória em uso, o impacto é alto
IDLE_PROCESS_MIN_MB       = 50   # memória que faz um processo parado entrar na lista
PROCESS_SAMPLE_SECONDS    = 1    # durante quanto tempo se mede o CPU de cada processo

# ==============================================================================
# 7. EXTERNAL TOOLS
# ==============================================================================
POWERSHELL_TIMEOUT_SECONDS = 60   # tempo máximo de uma consulta ao PowerShell
WINGET_TIMEOUT_SECONDS     = 120  # tempo máximo da lista de atualizações do winget
WINGET_CACHE_SECONDS       = 120  # durante quanto tempo se reaproveita a última lista do winget
GIT_TIMEOUT_SECONDS        = 15   # tempo máximo de uma consulta ao git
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
DISK_WEAR_ATTENTION_PERCENT  = 80    # a partir deste desgaste de um SSD, pede atenção
DISK_WEAR_PROBLEM_PERCENT    = 95    # a partir deste, o desgaste é um problema
DISK_TEMPERATURE_ATTENTION_C = 60    # a partir desta temperatura de um disco, pede atenção
DISK_TEMPERATURE_PROBLEM_C   = 70    # a partir desta, a temperatura é um problema
STABILITY_WINDOW_DAYS        = 30    # dias que se olham para trás nos encerramentos e ecrãs azuis
APP_CRASH_WINDOW_DAYS        = 7     # dias que se olham para trás nas falhas de programas
STABILITY_FAILURES_ATTENTION = 1     # a partir de tantos encerramentos ou ecrãs azuis, pede atenção
STABILITY_FAILURES_PROBLEM   = 3     # a partir de tantos, é um problema
APP_CRASH_ATTENTION          = 5     # a partir de tantas falhas de programas, pede atenção
WINDOWS_SUPPORT_WARNING_DAYS = 90    # faltando tantos dias para o fim do suporte, pede atenção
PING_HOST                    = "1.1.1.1"  # endereço a que se mede a resposta da Internet
PING_COUNT                   = 10    # pedidos com que se mede cada resposta
DNS_TEST_NAME                = "www.msftconnecttest.com"  # nome com que se medem os servidores DNS
ROUTER_LATENCY_ATTENTION_MS  = 30    # a partir deste tempo de resposta do router, pede atenção
ROUTER_LATENCY_PROBLEM_MS    = 100   # a partir deste, é um problema
NETWORK_LATENCY_ATTENTION_MS = 100   # a partir deste tempo de resposta da Internet, pede atenção
NETWORK_LATENCY_PROBLEM_MS   = 300   # a partir deste, é um problema
NETWORK_LOSS_ATTENTION_PERCENT = 10  # a partir destas perdas, a ligação pede atenção
NETWORK_LOSS_PROBLEM_PERCENT = 30    # a partir destas, são um problema
WIFI_SIGNAL_ATTENTION_PERCENT = 60   # abaixo deste sinal do Wi-Fi, pede atenção
WIFI_SIGNAL_PROBLEM_PERCENT  = 35    # abaixo deste, o sinal é um problema
DNS_ATTENTION_MS             = 150   # a partir deste tempo, um servidor DNS pede atenção
# Fim das atualizações do Windows 10 e 11 Home e Pro, por versão (ano-mês-dia). A Microsoft publica
# estas datas em learn.microsoft.com/lifecycle e as versões novas só entram aqui à mão
WINDOWS_SUPPORT_END_DATES = {
    "10-22H2": "2025-10-14",
    "11-22H2": "2024-10-08",
    "11-23H2": "2025-11-11",
    "11-24H2": "2026-10-13",
    "11-25H2": "2027-10-12",
    "11-26H2": "2028-10-10",
}
