"""Permissoes das ferramentas: o que a pessoa liberou na engrenagem (aba Permissoes).

Modelo (nomes fixos, guardado em ``preferencias.json`` na chave ``"permissoes"``)::

    {"arquivos": "nenhum" | "ler" | "ler_gravar" | "ler_gravar_excluir",
     "apps": bool, "internet": bool, "email": bool, "outros_drives": bool,
     "tela": bool}

A chave "tela" (ver a tela quando o senhor pedir, um quadro so) chegou depois
das outras: arquivo/pagina antigos sem ela valem como desligada, e ``validar``
aceita o modelo antigo sem "tela" (compatibilidade) -- mas nenhuma outra
chave pode faltar, e chave a mais continua recusando tudo.

Regras:
- PADRAO TUDO DESLIGADO. Sem chave no arquivo, arquivo corrompido ou valor estranho: desligado.
- So ``current_time`` e a memoria (``lembrar``/``esquecer``/``o_que_voce_lembra``) sao sempre
  liberadas: a memoria so mexe no ``memoria.json`` da pasta de dados do proprio app, nunca
  nos arquivos do usuario, entao nao pede permissao de arquivos.
- Ferramenta que nao esta no mapa ``EXIGENCIAS`` fica bloqueada (lista fechada).
- ``outros_drives`` e um modificador aplicado no caminho (``PathGuard``), nao uma ferramenta.

Este modulo nao le disco: quem le e grava e ``jarvis.ui.preferencias``. Nada aqui levanta
excecao para quem chama.
"""

from __future__ import annotations

import types
from collections.abc import Mapping
from typing import Any

# Frase de "Outros discos" desligado (a recusa acontece no PathGuard, em security.py).
from jarvis.tools.security import MSG_OUTROS_DRIVES as MSG_OUTROS_DRIVES

# ------------------------------------------------------------------ modelo
CHAVE_ARQUIVOS = "arquivos"
CHAVE_APPS = "apps"
CHAVE_INTERNET = "internet"
CHAVE_EMAIL = "email"
CHAVE_OUTROS_DRIVES = "outros_drives"
CHAVE_TELA = "tela"

# Niveis de Arquivos, do menor para o maior (cada um inclui os anteriores).
NIVEIS_ARQUIVOS: tuple[str, ...] = ("nenhum", "ler", "ler_gravar", "ler_gravar_excluir")
CHAVES_BOOL: tuple[str, ...] = (
    CHAVE_APPS,
    CHAVE_INTERNET,
    CHAVE_EMAIL,
    CHAVE_OUTROS_DRIVES,
    CHAVE_TELA,
)
CHAVES: tuple[str, ...] = (CHAVE_ARQUIVOS, *CHAVES_BOOL)

PADRAO: Mapping[str, Any] = types.MappingProxyType(
    {
        CHAVE_ARQUIVOS: "nenhum",
        CHAVE_APPS: False,
        CHAVE_INTERNET: False,
        CHAVE_EMAIL: False,
        CHAVE_OUTROS_DRIVES: False,
        CHAVE_TELA: False,
    }
)

# ------------------------------------------------------- ferramenta -> exigencia
# Cada exigencia e (chave, valor minimo). Para "arquivos", o valor e o nivel minimo; para as
# outras, True. None = sempre liberada.
_LER = (CHAVE_ARQUIVOS, "ler")
_GRAVAR = (CHAVE_ARQUIVOS, "ler_gravar")
_EXCLUIR = (CHAVE_ARQUIVOS, "ler_gravar_excluir")
EXIGENCIAS: Mapping[str, tuple[str, Any] | None] = types.MappingProxyType(
    {
        "current_time": None,
        # programas
        "list_open_apps": (CHAVE_APPS, True),
        "open_app": (CHAVE_APPS, True),
        "close_app": (CHAVE_APPS, True),
        # internet
        "open_website": (CHAVE_INTERNET, True),
        "web_search": (CHAVE_INTERNET, True),
        # youtube: texto pelo Gemini e links (Studio/canal); tudo pela chave "internet"
        "ideia_video": (CHAVE_INTERNET, True),
        "titulo_video": (CHAVE_INTERNET, True),
        "roteiro_shorts": (CHAVE_INTERNET, True),
        "descricao_hashtags": (CHAVE_INTERNET, True),
        "ideia_thumbnail": (CHAVE_INTERNET, True),
        "roteiro_video_longo": (CHAVE_INTERNET, True),
        "planejar_semana": (CHAVE_INTERNET, True),
        "abrir_youtube_studio": (CHAVE_INTERNET, True),
        "abrir_meu_canal": (CHAVE_INTERNET, True),
        # geral: resumir e traduzir pelo Gemini; anotar em arquivo
        "resumir_texto": (CHAVE_INTERNET, True),
        "traduzir": (CHAVE_INTERNET, True),
        "anotar": _GRAVAR,
        # memoria: so o memoria.json da pasta do proprio app; sempre liberada
        "lembrar": None,
        "esquecer": None,
        "o_que_voce_lembra": None,
        # e-mail (so prepara; nunca envia) e leitura da caixa de entrada (IMAP)
        "draft_email": (CHAVE_EMAIL, True),
        "ler_emails": (CHAVE_EMAIL, True),
        "resumir_emails": (CHAVE_EMAIL, True),
        # financas: dados locais na pasta do app (como a memoria); dicas usam IA
        "registrar_gasto": None,
        "registrar_ganho": None,
        "resumo_financeiro": None,
        "definir_meta_economia": None,
        "dicas_financeiras": (CHAVE_INTERNET, True),
        # tempo: timer, cronometro, lembretes e pomodoro (tudo local)
        "criar_timer": None,
        "listar_timers": None,
        "cancelar_timer": None,
        "iniciar_cronometro": None,
        "parar_cronometro": None,
        "ver_cronometro": None,
        "criar_lembrete": None,
        "listar_lembretes": None,
        "apagar_lembrete": None,
        "iniciar_pomodoro": None,
        "parar_pomodoro": None,
        "status_pomodoro": None,
        # internet: clima, noticias, cambio, bom dia e favoritos
        "clima": (CHAVE_INTERNET, True),
        "noticias": (CHAVE_INTERNET, True),
        "cambio": (CHAVE_INTERNET, True),
        "converter_moeda": (CHAVE_INTERNET, True),
        "bom_dia": (CHAVE_INTERNET, True),
        "abrir_favorito": (CHAVE_INTERNET, True),
        "listar_favoritos": None,
        # utilidades locais e com IA
        "calculadora": None,
        "converter_medida": None,
        "copiar_texto": None,
        "ler_copiado": _LER,
        "resumir_copiado": (CHAVE_INTERNET, True),
        "salvar_ditado": _GRAVAR,
        "tirar_print": _GRAVAR,
        "descrever_tela": (CHAVE_INTERNET, True),
        # visao de tela leve: um quadro sob demanda, permissao propria (desligada)
        "ver_tela": (CHAVE_TELA, True),
        "gerar_quiz": (CHAVE_INTERNET, True),
        "explicar_simples": (CHAVE_INTERNET, True),
        # alexa (gatilho pela internet), agenda (link ICS) e aparelhos da rede
        "listar_comandos_alexa": None,
        "acionar_alexa": (CHAVE_INTERNET, True),
        "proximos_compromissos": (CHAVE_INTERNET, True),
        "listar_aparelhos": None,
        "ligar_pc": (CHAVE_INTERNET, True),
        "abrir_aparelho": (CHAVE_INTERNET, True),
        # modo tradutor: so muda o comportamento da conversa
        "ativar_tradutor": None,
        "desativar_tradutor": None,
        # diversao e utilidades rapidas (0.17.0): tudo local, sempre liberado
        "contar_piada": None,
        "charada": None,
        "fato_curioso": None,
        "cara_ou_coroa": None,
        "rolar_dado": None,
        "numero_aleatorio": None,
        "pedra_papel_tesoura": None,
        "sortear_nome": None,
        "trava_lingua": None,
        "frase_motivacional": None,
        "gerar_senha": None,
        "contar_texto": None,
        "inverter_texto": None,
        "transformar_texto": None,
        "soletrar": None,
        "sortear_cor": None,
        "paleta_cores": None,
        "calcular_idade": None,
        "dias_ate": None,
        "dia_da_semana": None,
        "calcular_imc": None,
        "regra_de_tres": None,
        "porcentagem": None,
        "media_notas": None,
        "tabuada": None,
        "palavra_ingles_do_dia": None,
        "nome_de_canal": None,
        "desafio_video": None,
        "ideia_e_se": None,
        "bloquear_tela": (CHAVE_APPS, True),
        # controle do PC (0.19.0): digitar, atalhos, mouse e rolagem, atras de "apps"
        "digitar_texto": (CHAVE_APPS, True),
        "abrir_e_digitar": (CHAVE_APPS, True),
        "pressionar_teclas": (CHAVE_APPS, True),
        "clicar_mouse": (CHAVE_APPS, True),
        "mover_mouse": (CHAVE_APPS, True),
        "rolar_pagina": (CHAVE_APPS, True),
        # mais diversao e utilidades (0.18.0): tudo local, sempre liberado
        "contar_historia": None,
        "gerador_apelido": None,
        "sortear_times": None,
        "calcular_gorjeta": None,
        "numero_por_extenso": None,
        "adivinhar_numero": None,
        "verdade_ou_desafio": None,
        "frase_do_dia": None,
        "horoscopo_divertido": None,
        "nome_de_pet": None,
        "rima_com": None,
        "converter_tempo": None,
        "numeros_primos": None,
        "emoji_do_dia": None,
        # novidades (0.21.0): rotinas, saude do PC e dia a dia
        "rotina_bom_dia": (CHAVE_INTERNET, True),
        "rotina_modo_estudo": (CHAVE_APPS, True),
        "rotina_modo_jogo": (CHAVE_APPS, True),
        "rotina_boa_noite": None,
        "saude_do_pc": None,
        "uso_de_disco": None,
        "limpar_temporarios": _EXCLUIR,
        "velocidade_internet": (CHAVE_INTERNET, True),
        "processos_pesados": None,
        "manchetes_tecnologia": (CHAVE_INTERNET, True),
        "taxa_selic": (CHAVE_INTERNET, True),
        "tocar_musica": (CHAVE_INTERNET, True),
        "abrir_whatsapp_web": (CHAVE_INTERNET, True),
        "abrir_gmail": (CHAVE_INTERNET, True),
        "abrir_maps": (CHAVE_INTERNET, True),
        "nascer_do_sol": (CHAVE_INTERNET, True),
        "qualidade_do_ar": (CHAVE_INTERNET, True),
        "quiz_pergunta": None,
        "fato_do_espaco": None,
        "desafio_fitness_leve": None,
        "receita_rapida": None,
        "ideia_de_desenho": None,
        "fase_da_lua": None,
        "gerador_nome_usuario": None,
        # extras (0.24.0): WhatsApp honesto, aparencia, utilidades, estudo e diversao
        "whatsapp_abrir_conversa": (CHAVE_INTERNET, True),
        "whatsapp_link_mensagem": None,
        "whatsapp_preparar_resposta": (CHAVE_INTERNET, True),
        "whatsapp_modelos_mensagem": None,
        # envio em dois passos (0.31.0): preparar/cancelar so mexem no rascunho
        # em memoria; confirmar abre o WhatsApp Web (internet). Quem aperta
        # "enviar" la dentro e sempre a pessoa.
        "whatsapp_preparar_envio": None,
        "whatsapp_confirmar_envio": (CHAVE_INTERNET, True),
        "whatsapp_cancelar_envio": None,
        "mudar_tema_cor": None,
        "mudar_visual": None,
        "validar_cpf": None,
        "validar_cnpj": None,
        "numero_romano": None,
        "converter_base_numerica": None,
        "juros_compostos": None,
        "parcela_financiamento": None,
        "dividir_conta": None,
        "custo_combustivel_viagem": None,
        "horario_em_outra_cidade": None,
        "formatar_telefone": None,
        "tempo_para_baixar": None,
        "converter_bytes": None,
        "forca_da_senha": None,
        "elemento_tabela_periodica": None,
        "flashcards_estudo": (CHAVE_INTERNET, True),
        "plano_de_estudo": (CHAVE_INTERNET, True),
        "corrigir_texto": (CHAVE_INTERNET, True),
        "sinonimos_antonimos": (CHAVE_INTERNET, True),
        "criar_mnemonico": (CHAVE_INTERNET, True),
        "adicionar_tarefa": None,
        "listar_tarefas": None,
        "concluir_tarefa": None,
        "apagar_tarefa": None,
        "priorizar_tarefas": (CHAVE_INTERNET, True),
        "registrar_habito": None,
        "ver_habitos": None,
        "info_do_sistema": None,
        "ping_site": (CHAVE_INTERNET, True),
        "arquivos_grandes": _LER,
        "endereco_ip_local": None,
        "descrever_imagem_arquivo": (CHAVE_INTERNET, True),
        "respiracao_guiada": None,
        "alongamento_guiado": None,
        "descanso_para_os_olhos": None,
        "buscar_cep": (CHAVE_INTERNET, True),
        "consultar_ddd": (CHAVE_INTERNET, True),
        "feriados_do_ano": (CHAVE_INTERNET, True),
        "cotacao_cripto": (CHAVE_INTERNET, True),
        "chuva_proximas_horas": (CHAVE_INTERNET, True),
        "consultar_cnpj": (CHAVE_INTERNET, True),
        "jogo_da_forca": None,
        "quiz_capitais": None,
        "embaralhar_palavra": None,
        "desafio_matematica_rapido": None,
        # calendario embutido, criacao e produtividade (0.26.0): dados locais
        # do app nao pedem permissao; arquivo do usuario pede ler/gravar
        "criar_compromisso": None,
        "listar_compromissos_calendario": None,
        "editar_compromisso": None,
        "apagar_compromisso": None,
        "buscar_compromisso": None,
        "proximo_compromisso": None,
        "exportar_calendario_ics": None,
        "importar_calendario_ics": None,
        "criar_desenho": _GRAVAR,
        "gerar_imagem_ia": (CHAVE_INTERNET, True),
        "editar_imagem": _GRAVAR,
        "paleta_para_desenho": None,
        "ideia_desenho_detalhada": None,
        "briefing_edicao_video": _GRAVAR,
        "storyboard_video": _GRAVAR,
        "variantes_gancho": None,
        "plano_edicao_video": _GRAVAR,
        "gerar_legenda_video": _GRAVAR,
        "editar_video": _GRAVAR,
        "editar_video_profissional": _GRAVAR,
        "criar_video_slideshow": _GRAVAR,
        "criar_video_animado": _GRAVAR,
        "conversa_proativa": None,
        "info_video": _LER,
        "criar_nota": None,
        "listar_notas": None,
        "buscar_nota": None,
        "apagar_nota": None,
        "registrar_diario": None,
        "ler_diario": None,
        "criar_rotina": None,
        "listar_rotinas": None,
        "executar_rotina": None,
        "apagar_rotina": None,
        "salvar_copiado": None,
        "listar_copiados": None,
        "habilidades": None,
        "plano_do_dia": None,
        "backup_dados": None,
        "decidir_por_mim": None,
        # leves (0.31.0): midia/energia atras de "apps"; otimizar apaga
        # temporarios (nivel excluir); foco e compras sao dados locais do app
        "controle_midia": (CHAVE_APPS, True),
        "otimizar_pc": _EXCLUIR,
        "modo_foco": None,
        "energia_pc": (CHAVE_APPS, True),
        "lista_de_compras": None,
        # arquivos: ler
        "list_folder": _LER,
        "find_file": _LER,
        "open_file": _LER,
        "read_file": _LER,
        # arquivos: ler e gravar
        "create_folder": _GRAVAR,
        "move_or_rename": _GRAVAR,
        "copy_item": _GRAVAR,
        "create_text_file": _GRAVAR,
        "write_word_document": _GRAVAR,
        # arquivos: excluir (a janela Sim/Nao continua obrigatoria)
        "delete_to_trash": _EXCLUIR,
    }
)

# Nomes que a pessoa ve/ouve (com acento), usados na mensagem de bloqueio.
NOMES_AMIGAVEIS: Mapping[str, str] = types.MappingProxyType(
    {
        "list_open_apps": "ver os programas abertos",
        "open_app": "abrir programas",
        "close_app": "fechar programas",
        "open_website": "abrir sites",
        "web_search": "pesquisar na internet",
        "ideia_video": "sugerir ideias de vídeo",
        "titulo_video": "criar títulos para vídeo",
        "roteiro_shorts": "criar roteiros de Shorts",
        "descricao_hashtags": "criar descrições e hashtags",
        "ideia_thumbnail": "criar textos para thumbnail",
        "roteiro_video_longo": "criar roteiros de vídeo longo",
        "planejar_semana": "planejar a semana do canal",
        "abrir_youtube_studio": "abrir o YouTube Studio",
        "abrir_meu_canal": "abrir o seu canal no YouTube",
        "resumir_texto": "resumir textos",
        "traduzir": "traduzir textos",
        "anotar": "salvar anotações",
        "lembrar": "guardar na memória",
        "esquecer": "apagar da memória",
        "o_que_voce_lembra": "dizer o que lembra",
        "draft_email": "preparar e-mails",
        "ler_emails": "ler seus e-mails",
        "resumir_emails": "resumir seus e-mails",
        "dicas_financeiras": "dar dicas de dinheiro",
        "clima": "ver o clima",
        "noticias": "ver as notícias",
        "cambio": "ver o câmbio",
        "converter_moeda": "converter moedas",
        "bom_dia": "fazer o resumo de bom dia",
        "abrir_favorito": "abrir sites favoritos",
        "ler_copiado": "ler o texto copiado",
        "resumir_copiado": "resumir o texto copiado",
        "salvar_ditado": "salvar ditados",
        "tirar_print": "tirar print da tela",
        "descrever_tela": "descrever a tela",
        "ver_tela": "ver a tela quando você pedir",
        "gerar_quiz": "criar quizzes de estudo",
        "explicar_simples": "explicar assuntos",
        "acionar_alexa": "pedir coisas para a Alexa",
        "proximos_compromissos": "ver sua agenda",
        "ligar_pc": "ligar outro computador pela rede",
        "abrir_aparelho": "abrir aparelhos da rede",
        "contar_piada": "contar piadas",
        "charada": "fazer charadas",
        "fato_curioso": "contar fatos curiosos",
        "cara_ou_coroa": "jogar cara ou coroa",
        "rolar_dado": "rolar dados",
        "numero_aleatorio": "sortear números",
        "pedra_papel_tesoura": "jogar pedra, papel e tesoura",
        "sortear_nome": "sortear nomes",
        "trava_lingua": "falar trava-línguas",
        "frase_motivacional": "falar frases motivacionais",
        "gerar_senha": "gerar senhas fortes",
        "contar_texto": "contar palavras de textos",
        "inverter_texto": "inverter textos",
        "transformar_texto": "transformar textos",
        "soletrar": "soletrar palavras",
        "sortear_cor": "sortear cores",
        "paleta_cores": "criar paletas de cores",
        "calcular_idade": "calcular idades",
        "dias_ate": "contar dias até uma data",
        "dia_da_semana": "dizer o dia da semana de uma data",
        "calcular_imc": "calcular o IMC",
        "regra_de_tres": "resolver regra de três",
        "porcentagem": "calcular porcentagens",
        "media_notas": "calcular média de notas",
        "tabuada": "falar tabuadas",
        "palavra_ingles_do_dia": "ensinar a palavra em inglês do dia",
        "nome_de_canal": "sugerir nomes de canal",
        "desafio_video": "sugerir desafios de vídeo",
        "ideia_e_se": "lançar ideias criativas",
        "bloquear_tela": "bloquear a tela",
        "digitar_texto": "digitar textos nos programas",
        "abrir_e_digitar": "abrir programas e digitar neles",
        "pressionar_teclas": "apertar teclas e atalhos",
        "clicar_mouse": "clicar com o mouse",
        "mover_mouse": "mover o mouse",
        "rolar_pagina": "rolar páginas",
        "contar_historia": "contar histórias",
        "gerador_apelido": "inventar apelidos",
        "sortear_times": "sortear times",
        "calcular_gorjeta": "calcular gorjetas",
        "numero_por_extenso": "escrever números por extenso",
        "adivinhar_numero": "jogar de adivinhar o número",
        "verdade_ou_desafio": "jogar verdade ou desafio",
        "frase_do_dia": "falar a frase do dia",
        "horoscopo_divertido": "falar o horóscopo divertido",
        "nome_de_pet": "sugerir nomes de pet",
        "rima_com": "achar rimas",
        "converter_tempo": "converter tempo",
        "numeros_primos": "listar números primos",
        "emoji_do_dia": "mostrar o emoji do dia",
        "rotina_bom_dia": "fazer a rotina de bom dia",
        "rotina_modo_estudo": "ligar o modo estudo",
        "rotina_modo_jogo": "ligar o modo jogo",
        "rotina_boa_noite": "fazer a rotina de boa noite",
        "saude_do_pc": "ver a saúde do PC",
        "uso_de_disco": "ver o uso do disco",
        "limpar_temporarios": "limpar arquivos temporários",
        "velocidade_internet": "medir a velocidade da internet",
        "processos_pesados": "ver os programas pesados",
        "manchetes_tecnologia": "ver manchetes de tecnologia",
        "taxa_selic": "ver a taxa Selic",
        "tocar_musica": "abrir músicas no Spotify",
        "abrir_whatsapp_web": "abrir o WhatsApp Web",
        "abrir_gmail": "abrir o Gmail",
        "abrir_maps": "abrir lugares no Maps",
        "nascer_do_sol": "ver o nascer do sol",
        "qualidade_do_ar": "ver a qualidade do ar",
        "quiz_pergunta": "fazer perguntas de quiz",
        "fato_do_espaco": "contar fatos do espaço",
        "desafio_fitness_leve": "sugerir exercícios leves",
        "receita_rapida": "sugerir receitas rápidas",
        "ideia_de_desenho": "sugerir ideias de desenho",
        "fase_da_lua": "dizer a fase da lua",
        "gerador_nome_usuario": "inventar nomes de usuário",
        "whatsapp_abrir_conversa": "abrir conversas do WhatsApp",
        "whatsapp_link_mensagem": "gerar links do WhatsApp",
        "whatsapp_preparar_resposta": "preparar respostas do WhatsApp",
        "whatsapp_modelos_mensagem": "usar modelos de mensagem",
        "whatsapp_preparar_envio": "preparar mensagens do WhatsApp para conferir",
        "whatsapp_confirmar_envio": "abrir a conversa do WhatsApp com a mensagem pronta",
        "whatsapp_cancelar_envio": "cancelar mensagens do WhatsApp preparadas",
        "mudar_tema_cor": "mudar a cor do tema",
        "mudar_visual": "mudar o visual do orbe",
        "validar_cpf": "validar CPF",
        "validar_cnpj": "validar CNPJ",
        "numero_romano": "converter algarismos romanos",
        "converter_base_numerica": "converter bases numéricas",
        "juros_compostos": "calcular juros compostos",
        "parcela_financiamento": "calcular parcelas de financiamento",
        "dividir_conta": "dividir contas",
        "custo_combustivel_viagem": "calcular o custo de combustível",
        "horario_em_outra_cidade": "ver o horário em outras cidades",
        "formatar_telefone": "formatar telefones",
        "tempo_para_baixar": "estimar tempo de download",
        "converter_bytes": "converter tamanhos de arquivo",
        "forca_da_senha": "avaliar a força de senhas",
        "elemento_tabela_periodica": "consultar a tabela periódica",
        "flashcards_estudo": "criar flashcards de estudo",
        "plano_de_estudo": "montar planos de estudo",
        "corrigir_texto": "corrigir textos",
        "sinonimos_antonimos": "dizer sinônimos e antônimos",
        "criar_mnemonico": "criar frases para decorar",
        "adicionar_tarefa": "anotar tarefas",
        "listar_tarefas": "ver as tarefas",
        "concluir_tarefa": "concluir tarefas",
        "apagar_tarefa": "apagar tarefas",
        "priorizar_tarefas": "priorizar tarefas",
        "registrar_habito": "registrar hábitos",
        "ver_habitos": "ver os hábitos",
        "info_do_sistema": "ver as informações do sistema",
        "ping_site": "medir o tempo de resposta de sites",
        "arquivos_grandes": "achar os arquivos grandes",
        "endereco_ip_local": "dizer o IP do computador",
        "descrever_imagem_arquivo": "descrever imagens de arquivo",
        "respiracao_guiada": "guiar a respiração",
        "alongamento_guiado": "guiar alongamentos",
        "descanso_para_os_olhos": "lembrar o descanso dos olhos",
        "buscar_cep": "buscar endereços por CEP",
        "consultar_ddd": "consultar DDDs",
        "feriados_do_ano": "ver os feriados do ano",
        "cotacao_cripto": "ver a cotação de criptomoedas",
        "chuva_proximas_horas": "ver a chance de chuva",
        "consultar_cnpj": "consultar dados de CNPJ",
        "jogo_da_forca": "jogar forca",
        "quiz_capitais": "fazer quiz de capitais",
        "embaralhar_palavra": "embaralhar palavras",
        "desafio_matematica_rapido": "fazer desafios de matemática",
        "list_folder": "ver o que tem nas pastas",
        "find_file": "procurar arquivos",
        "open_file": "abrir arquivos",
        "read_file": "ler arquivos",
        "create_folder": "criar pastas",
        "move_or_rename": "mover ou renomear arquivos",
        "copy_item": "copiar arquivos",
        "create_text_file": "criar arquivos de texto",
        "write_word_document": "criar documentos do Word",
        "delete_to_trash": "mandar arquivos para a Lixeira",
        "registrar_gasto": "registrar gastos",
        "registrar_ganho": "registrar ganhos",
        "resumo_financeiro": "ver suas finanças",
        "definir_meta_economia": "definir meta de economia",
        "criar_timer": "criar timers",
        "listar_timers": "ver os timers",
        "cancelar_timer": "cancelar timers",
        "iniciar_cronometro": "usar o cronômetro",
        "parar_cronometro": "usar o cronômetro",
        "ver_cronometro": "ver o cronômetro",
        "criar_lembrete": "criar lembretes",
        "listar_lembretes": "ver os lembretes",
        "apagar_lembrete": "apagar lembretes",
        "iniciar_pomodoro": "usar o Pomodoro",
        "parar_pomodoro": "usar o Pomodoro",
        "status_pomodoro": "ver o Pomodoro",
        "listar_favoritos": "ver os sites favoritos",
        "calculadora": "fazer contas",
        "converter_medida": "converter medidas",
        "copiar_texto": "copiar textos",
        "listar_comandos_alexa": "ver os comandos da Alexa",
        "listar_aparelhos": "ver os aparelhos",
        "ativar_tradutor": "ligar o Modo Tradutor",
        "desativar_tradutor": "desligar o Modo Tradutor",
        "criar_compromisso": "marcar compromissos no calendário",
        "listar_compromissos_calendario": "ver seu calendário",
        "editar_compromisso": "editar compromissos",
        "apagar_compromisso": "apagar compromissos",
        "buscar_compromisso": "procurar no calendário",
        "proximo_compromisso": "dizer o próximo compromisso",
        "exportar_calendario_ics": "exportar seu calendário",
        "importar_calendario_ics": "importar um calendário",
        "criar_desenho": "criar desenhos",
        "gerar_imagem_ia": "gerar imagens com IA",
        "editar_imagem": "editar imagens",
        "paleta_para_desenho": "sugerir cores para desenho",
        "ideia_desenho_detalhada": "dar ideias de desenho",
        "briefing_edicao_video": "preparar a edição de vídeo",
        "storyboard_video": "montar o storyboard do vídeo",
        "variantes_gancho": "criar ganchos de vídeo",
        "plano_edicao_video": "planejar a edição de vídeo",
        "gerar_legenda_video": "gerar legendas de vídeo",
        "editar_video": "editar vídeos",
        "editar_video_profissional": "editar vídeos profissionalmente",
        "criar_video_slideshow": "criar vídeos de fotos",
        "criar_video_animado": "criar vídeos animados de verdade",
        "conversa_proativa": "puxar assunto quando estiver quieto",
        "info_video": "ver informações de vídeo",
        "criar_nota": "guardar notas",
        "listar_notas": "listar suas notas",
        "buscar_nota": "procurar nas notas",
        "apagar_nota": "apagar notas",
        "registrar_diario": "escrever no diário",
        "ler_diario": "ler seu diário",
        "criar_rotina": "criar rotinas",
        "listar_rotinas": "listar rotinas",
        "executar_rotina": "mostrar uma rotina",
        "apagar_rotina": "apagar rotinas",
        "salvar_copiado": "guardar textos copiados",
        "listar_copiados": "listar textos guardados",
        "habilidades": "mostrar o que sei fazer",
        "plano_do_dia": "resumir seu dia",
        "backup_dados": "fazer backup dos dados",
        "decidir_por_mim": "sortear uma decisão",
        "controle_midia": "controlar a música e o volume",
        "otimizar_pc": "otimizar o PC limpando temporários",
        "modo_foco": "ligar o modo foco",
        "energia_pc": "desligar, reiniciar ou suspender o computador",
        "lista_de_compras": "cuidar da lista de compras",
    }
)
NOME_DESCONHECIDO = "ação desconhecida"

MSG_BLOQUEIO = (
    "Essa ação está desligada nas permissões ({nome}). Para liberar, abra a engrenagem e vá "
    "em Permissões."
)
MSG_BLOQUEIO_TELA = (
    "Ver a tela está desligado nas permissões, senhor. Para liberar, abra a engrenagem, "
    'vá em Permissões e ligue "Ver a tela". Aí é só pedir de novo.'
)

# Textos do painel (aba Permissoes e passo do assistente). A pagina tambem tem uma copia
# fixa, usada fora do app; estes vem do Python via ``permissoes_estado()``.
DESCRICOES_ARQUIVOS: Mapping[str, str] = types.MappingProxyType(
    {
        "nenhum": "Não mexe em nenhum arquivo nem pasta.",
        "ler": "Vê pastas, procura, abre e lê arquivos. Não muda nada.",
        "ler_gravar": "Também cria pastas e documentos, copia, move e renomeia.",
        "ler_gravar_excluir": (
            "Também manda arquivos para a Lixeira. Mesmo assim ele sempre pergunta antes de apagar."
        ),
    }
)
ROTULOS_ARQUIVOS: Mapping[str, str] = types.MappingProxyType(
    {
        "nenhum": "Nenhum",
        "ler": "Só ler",
        "ler_gravar": "Ler e gravar",
        "ler_gravar_excluir": "Ler, gravar e excluir",
    }
)
DESCRICOES_CHAVES: Mapping[str, tuple[str, str]] = types.MappingProxyType(
    {
        CHAVE_APPS: (
            "Abrir, fechar e controlar programas",
            "Abre, fecha e lista os programas pelo nome. Também digita textos neles, "
            "aperta atalhos seguros e usa o mouse (mover, clicar e rolar a página).",
        ),
        CHAVE_INTERNET: (
            "Abrir sites, pesquisar e YouTube",
            "Abre sites, faz pesquisas, resume e traduz textos, usa as funções de YouTube "
            "e também clima, notícias, câmbio, dicas de dinheiro, quiz, Alexa, agenda e "
            "aparelhos da rede local.",
        ),
        CHAVE_EMAIL: (
            "E-mails: preparar e ler",
            "Deixa o e-mail pronto para você enviar e, se você conectar sua caixa de entrada, "
            "lê e resume os e-mails recentes. Ele nunca envia.",
        ),
        CHAVE_OUTROS_DRIVES: (
            "Outros discos",
            "Também mexe em outros discos, como D: ou pendrive. Desligado: só nas suas pastas.",
        ),
        CHAVE_TELA: (
            "Ver a tela",
            "Só captura a tela quando você pedir, "
            "numa imagem reduzida. Nada fica gravado e, parado, não gasta RAM.",
        ),
    }
)
SEMPRE_BLOQUEADO: tuple[str, ...] = (
    "Arquivos de chave e senha (.env e afins)",
    "Pasta do Windows",
    "Arquivos de Programas",
    "ProgramData",
    "Raiz dos discos (como C:\\)",
    "A pasta do próprio Vértice e das configurações dele",
    "Terminal, PowerShell, Prompt de Comando, Regedit, executáveis e scripts",
    "Pastas de rede",
)


def normalizar(bruto: object) -> dict[str, Any]:
    """Devolve um dicionario COMPLETO e valido; qualquer valor invalido vira desligado.

    Args:
        bruto: o que veio do preferencias.json (pode ser qualquer coisa).
    """
    resultado = dict(PADRAO)
    if not isinstance(bruto, Mapping):
        return resultado
    nivel = bruto.get(CHAVE_ARQUIVOS)
    if isinstance(nivel, str) and nivel in NIVEIS_ARQUIVOS:
        resultado[CHAVE_ARQUIVOS] = nivel
    for chave in CHAVES_BOOL:
        # So True de verdade liga (1, "sim", "true" nao contam).
        resultado[chave] = bruto.get(chave) is True
    return resultado


def validar(dados: object) -> dict[str, Any] | None:
    """Validacao ESTRITA do que a pagina mandou: devolve o modelo completo ou None.

    Diferente de ``normalizar``, aqui qualquer coisa errada recusa tudo: precisa ter
    EXATAMENTE as chaves do modelo, ``arquivos`` com um dos 4 niveis e as outras com
    bool de verdade. Unica excecao (compatibilidade): o modelo antigo, sem a chave
    "tela", e aceito e vale como tela desligada -- quem grava preserva o valor salvo
    de "tela" nesse caso (``jarvis.ui.preferencias.salvar_permissoes``).

    Args:
        dados: dicionario vindo do JavaScript.
    """
    if not isinstance(dados, Mapping):
        return None
    chaves = set(dados)
    if chaves != set(CHAVES) and chaves != set(CHAVES) - {CHAVE_TELA}:
        return None
    nivel = dados[CHAVE_ARQUIVOS]
    if not isinstance(nivel, str) or nivel not in NIVEIS_ARQUIVOS:
        return None
    presentes = [chave for chave in CHAVES_BOOL if chave in dados]
    if any(not isinstance(dados[chave], bool) for chave in presentes):
        return None
    return {
        CHAVE_ARQUIVOS: nivel,
        **{chave: dados.get(chave, False) for chave in CHAVES_BOOL},
    }


def nome_amigavel(ferramenta: str) -> str:
    """Nome em portugues da acao (para a mensagem de bloqueio)."""
    return NOMES_AMIGAVEIS.get(ferramenta, NOME_DESCONHECIDO)


def permitido(ferramenta: str, permissoes: object) -> bool:
    """True se a ferramenta pode rodar com estas permissoes (lista fechada).

    Args:
        ferramenta: nome da ferramenta (ex.: "open_app").
        permissoes: modelo (sera normalizado; invalido = desligado).
    """
    if not isinstance(ferramenta, str) or ferramenta not in EXIGENCIAS:
        return False
    exigencia = EXIGENCIAS[ferramenta]
    if exigencia is None:
        return True
    atuais = normalizar(permissoes)
    chave, minimo = exigencia
    if chave == CHAVE_ARQUIVOS:
        return NIVEIS_ARQUIVOS.index(atuais[CHAVE_ARQUIVOS]) >= NIVEIS_ARQUIVOS.index(minimo)
    return atuais[chave] is True


def mensagem_bloqueio(ferramenta: str) -> str:
    """Frase devolvida a IA quando a ferramenta esta desligada."""
    if ferramenta == "ver_tela":
        return MSG_BLOQUEIO_TELA
    return MSG_BLOQUEIO.format(nome=nome_amigavel(ferramenta))


def outros_drives(permissoes: object) -> bool:
    """True se o modificador "Outros discos" esta ligado."""
    return normalizar(permissoes)[CHAVE_OUTROS_DRIVES]


def tela_ligada(permissoes: object) -> bool:
    """True se "Ver a tela" esta ligado (padrao: desligado)."""
    return normalizar(permissoes)[CHAVE_TELA]


def descricao_painel() -> dict[str, Any]:
    """Textos do painel (sem estado): niveis, chaves e a lista "Sempre bloqueado"."""
    return {
        "niveis": [
            {
                "id": nivel,
                "rotulo": ROTULOS_ARQUIVOS[nivel],
                "descricao": DESCRICOES_ARQUIVOS[nivel],
            }
            for nivel in NIVEIS_ARQUIVOS
        ],
        "chaves": [
            {"id": chave, "rotulo": rotulo, "descricao": descricao}
            for chave, (rotulo, descricao) in DESCRICOES_CHAVES.items()
        ],
        "sempre_bloqueado": list(SEMPRE_BLOQUEADO),
    }
