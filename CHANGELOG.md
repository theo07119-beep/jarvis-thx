# Changelog

Todas as mudanças importantes do Vértice ficam registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[Versionamento Semântico](https://semver.org/lang/pt-BR/). O dia a dia do desenvolvimento está
em [docs/DIARIO.md](docs/DIARIO.md).

## [1.1.10] - 2026-12-18

- Final do dia: guardião sério de partículas (ombreiras, asas de energia, escudo), entrada com segurança dos salvos do Instagram (chave local, confirmação, permissão), inspirado em Jarvis/Ultron/Kobi sem copiar identidade.

## [1.1.0] - 2026-12-18

- **Oficial do dia — tela principal redesenhada:** boneco do Vértice grande com saudação, menu lateral largo e legível, paleta verde suave premium, fontes e espaçamento caprichados, atalhos enxutos e sem botões duplicados. Mesmas 249 funções, janela nativa leve, atualizar dentro do app e instalação em qualquer disco/pasta.

## [1.0.9] - 2026-12-18

- **Boneco do Vértice na tela inicial:** mascote original no centro do HUD (antena em V, fone, visor com olhos que piscam, boca que acompanha a fala, moletom verde com V, cachecol laranja e bracinhos acenando), com detalhes flutuantes e visual premium na janela nativa leve.
- **WhatsApp com automação segura:** página própria para preparar mensagem/modelo, conferir número e texto exatos e só então confirmar para abrir a conversa no WhatsApp Web com o texto pronto. Nada é enviado sozinho, sem API não oficial e sem ler conversas; quem aperta enviar é a pessoa.

## [1.0.8] - 2026-12-18

- Visual premium com skills de site: hierarquia tipográfica, respiro, bolhas de conversa e entrada de chat bonita.

## [1.0.7] - 2026-12-18

- Tela inicial estilo antigo/Ultron com orbe HUD central e protótipo instalável para iOS.

## [1.0.6] - 2026-12-18

- **Visual premium de verdade:** HUD escuro verde Vértice, orbe grande, página **Funções** com cartões clicáveis (resumo, ver tela, PC, música, calendário, e-mail, WhatsApp, vídeo, memória, foco, PC leve), comandos instantâneos na conversa e botões de mutar/desmutar e câmera em destaque no menu.

- **Conexões:** página nova (Gemini, voz ElevenLabs opcional, temas/vozes, calendário, e-mail, WhatsApp, várias IAs com reserva, atualizar). Windows/Linux são o principal; Android/iOS ficam como próximo passo honesto, sem prometer data.
- **Atualizar dentro do app:** botão “Atualizar agora” de um clique na janela nativa — checa a release oficial no GitHub, baixa o instalador, confere o SHA-256, instala em silêncio na mesma pasta (qualquer disco) e reabre sozinho.

## [1.0.5] - 2026-12-18

- Visual principal bonito: orbe grande animado com brilho e gradiente simulado, cartões de vidro, tipografia maior e marca Vértice, na janela nativa que funciona em qualquer PC.

## [1.0.4] - 2026-12-18

- Janela reorganizada e premium: menu lateral organizado, abre direto no painel bonito como programa normal, barrinha só opcional e sem recolher sozinho.

## [1.0.3] - 2026-12-18

- **Lindão de volta, na janela nativa:** aba Aparência com os 9 temas de cor
  (verde Vértice padrão), os 21 visuais/perfis do orbe desenhados em canvas
  nativo leve, os perfis de voz prontos + as 30 vozes com amostra, pessoinha
  editável e barrinha do topo configurável (hover liga/desliga, tempos de
  abrir/recolher, largura, posição centro/esquerda/direita/arrastada).
  Continua sem WebView2 — nada de tela branca/preta — leve e com 249 funções.

## [1.0.2] - 2026-12-18

- **Visual bonitão:** tema escuro verde Vértice, orbe animado leve com
  pessoinha em canvas nativo, cartões, abas estilizadas e barrinha bonita.
  Continua sem WebView2, leve, com as 249 funções e escolha de disco/pasta.

## [1.0.1] - 2026-12-18

- **Janela nativa, sem WebView2:** no Windows o WebView2 não pintava o
  conteúdo (barrinha branca, tela branca ao maximizar, só a voz funcionava).
  A janela agora é desenhada pelo próprio Windows (tkinter): barrinha no
  topo que abre o painel no hover/clique, conversa, chat, vídeo,
  configurações, permissões e atividade — sem depender de placa de vídeo,
  GPU ou cache de navegador. Backend, voz e as 249 funções são os mesmos;
  instalador continua com escolha de qualquer disco/pasta (C:, D:, HD, SSD).

## [1.0.0] - 2026-12-18

- **Vértice oficial 1.0.0 — interface simples que abre em qualquer PC:**
  a janela foi refeita em HTML simples, sem animação pesada: o conteúdo
  nasce visível na página (mesmo se algo falhar, nunca é tela preta/branca
  vazia), a barrinha só vale em janela baixa de verdade (janela grande
  nunca fica escondida atrás dela) e o WebView2 roda em modo software,
  com pasta de cache nova — funciona com ou sem placa de vídeo, com pouca
  ou muita RAM. Instalador continua com escolha de qualquer disco/pasta
  (C:, D:, HD, SSD) e atualização pelo próprio app.
- **Tudo continua:** voz, conversa por texto, resumo do dia, criar vídeo,
  câmera, permissões, voz do dono, confirmação por "sim" e as 249 funções.

## [0.36.0] - 2026-12-18

- **Base que funcionava, cara nova:** a interface voltou à base estável da era
  Jarvis (0.32) — a reformulação clara da 0.35 deixava a tela branca no PC.
  Sobre essa base, só o que muda é a identidade: tudo que estava escrito
  Jarvis virou Vértice, tema padrão **Verde Vértice** (quem estava no azul
  antigo migra uma vez), perfis/visuais com a cara do Vértice.
- **Funções novas mantidas:** voz do dono opcional, confirmação por "sim",
  instalador com escolha de disco/pasta, atualização pelo próprio app e as
  249 funções.
- **Leve sem quebrar:** desenho em 1x e barrinha a 8 fps.

## [0.35.2] - 2026-12-18

- **Fim da tela branca (causa achada):** janela grande/maximizada com o visual ainda em modo barrinha escondia tudo menos a barrinha no topo, e o fallback era escondido pela mesma regra. Agora há conteúdo inicial estático visível sem depender de canvas/JS, o fallback nasce visível e é isento da regra do mini, uma guarda de tamanho tira o visual do mini se a janela está grande, e falha da ponte nunca volta pro mini com a janela grande.

## [0.35.1] - 2026-12-18

- **Interface nunca branca vazia:** fallback visível com botão Recarregar se o script principal falhar/demorar (watchdog independente); barrinha com cores explícitas, sem depender de `color-mix`/animação, altura travada ao maximizar; canvas claro atrás do conteúdo; marca VÉRTICE no topo.

## [0.35.0] - 2026-12-18

- **Reformulação clara e leve:** interface clara (sem tela preta), barrinha branca com sombra suave, erro contido nunca deixa a janela morta.
- **Barrinha responde:** hover/clique em qualquer ponto abre o painel, com nova tentativa se a ponte interna atrasar.
- **Nome Vértice na janela:** título, ícone e instância única Vértice.
- **Mais leve:** barrinha em espera parada, 8 fps na barrinha, desenho em 1x.
- **Atualização pelo app:** instalador `Vertice-Setup` da release oficial, com reserva de nome antigo.

## [0.34.2] - 2026-12-18

- **Barrinha responde:** hover/clique em qualquer ponto da janelinha abre o painel, com nova tentativa se a ponte interna atrasar no primeiro toque.
- **Nome Vértice na janela:** título, ícone e instância única agora são Vértice (processo antigo do Jarvis não bloqueia mais a abertura).
- **Mais leve:** barrinha em espera/sem conexão fica parada (sem animação), teto de 8 fps na barrinha e resolução de desenho limitada a 1x.

## [0.34.1] - 2026-12-18

- **Instalador Windows com escolha de pasta/disco:** dá pra instalar no C:, no D:, em outro SSD/HD ou em qualquer pasta (ex.: `D:\Vertice`). O padrão continua sendo a pasta do usuário, sem administrador; se a pessoa escolher uma pasta protegida (Arquivos de Programas), o instalador oferece elevar. Atualizações silenciosas reutilizam a pasta já escolhida. Desinstalar remove só os arquivos que o instalador colocou, sem apagar a pasta inteira escolhida.

## [0.34.0] - 2026-12-18

- **Identidade Vértice em tudo que aparece:** assets só `Vertice-Setup`/`Vertice-Linux`, executável `Vertice.exe`/`./Vertice`, pasta `Vertice`, atalhos e dados em `Vértice`/`vertice` (dados antigos copiados automaticamente, sem apagar).
- **Novo `--diagnostico`:** mostra versão, sistema e pasta de dados, sem segredos.
- **Migração limpa:** instalador copia configurações antigas e atalhos Linux antigos são removidos pelo `instalar.sh`.

## [0.33.0] - 2026-12-18

- **Novo nome e logo: Vértice.** O assistente criado pelo Theo agora tem identidade própria (logo V com ponto de luz). Vídeos futuros usam Vértice. Configurações, memória e atualização de quem já tinha são preservadas.
- **Só a voz do dono (opcional, desligado por padrão):** lê 3 frases, guarda só números da voz no PC de quem baixou (nenhum áudio salvo) e compara falas novas. Trava de conveniência, não segurança de banco.
- **Confirmação por "sim":** ação importante fica pendente e só executa com o "sim"; "não" ou expirou, cancela.
- **Cérebro na nuvem, leve no PC:** IA via API (Gemini e outras configuráveis com reserva); o que roda local é só a parte leve no computador de quem baixou, sem modelo pesado.

## [0.32.0] - 2026-12-16

- **WhatsApp pelo PC com confirmação**: preparar mostra número e texto exatos e para; só após o "sim" abre o WhatsApp Web com a mensagem escrita — quem aperta enviar é a pessoa. Sem API não-oficial nem automação de envio.
- **Várias IAs de texto configuráveis com reserva**: ordem configurável, falha (limite/chave/tempo) cai para a próxima com aviso honesto, orçamento total de tempo para não travar PC fraco. Voz continua Gemini Live.
- **Funções leves novas (249 no total)**: controle de mídia/volume, otimizar PC num comando, modo foco/não perturbe, energia do PC só com confirmação explícita e cancelável, lista de compras e comandos locais instantâneos sem internet.

- **Ilha no topo redesenhada**: a pílula cresceu (480×76) e ganhou orbe com
  anel/núcleo, marca + estado em destaque, transcrição curta (sua e do Jarvis,
  pelo fim da fala), onda da voz maior e um gesto próprio para cada estado
  (ouvindo pulsa, pensando/executando gira, sem conexão apaga; em espera fica
  parada, para não pesar). Passar o mouse expande a ilha num painel contido
  (460×540) ancorado nela, com o ponto do estado no cabeçalho; os cartões do
  resumo do dia ganharam selo do tipo, faixa colorida e pontinhos de progresso.

## [0.31.0] - 2026-12-16

- **Estabilidade e leveza**: corrigidos o erro que impedia a pessoinha de
  abrir, loop ocupado quando a sessão caía, hover oscilando com rajada de
  redimensionamento e filas de áudio/comandos sem teto (RAM). Animação com
  teto de FPS por modo, DPR limitado e consultas bem mais espaçadas —
  pensado para PC fraco.
- **Monitor certo**: a barrinha lembra onde foi arrastada (monitor e
  posição) e o hover expande na mesma tela; se o monitor sumir, nasce no
  topo da tela principal.
- **Painelzinho elegante**: passar o mouse abre um painel contido
  (420×560) ancorado na barrinha, não uma tela gigante; janela grande só
  quando a pessoa pede.
- **Resumo do dia em cartões**: saudação, clima, compromissos/tarefas e
  manchetes, um cartão por vez, com Pular/Fechar (sem rede, o cartão é
  pulado honestamente).
- **Barrinha configurável**: tempos de abrir/fechar no hover nas
  Configurações; pílula mostra estado "executando" e transcrição curta.
- **WhatsApp com confirmação em dois passos**: pelo WhatsApp Web no próprio
  PC (login/QR da pessoa; o Jarvis não lê as conversas). Preparar mostra
  número e texto exatos e guarda um rascunho só na memória por 5 minutos;
  só depois do "sim" explícito a conversa abre com o texto escrito — quem
  aperta enviar é a pessoa. Sem API não-oficial, sem automação de envio.
- **Várias IAs de texto com reserva**: ordem configurável (API de
  configuração ou `JARVIS_PROVEDORES_TEXTO=groq,gemini,ollama`; Gemini,
  Groq, OpenRouter, Ollama local, OpenAI, Anthropic — chaves da própria
  pessoa). Se uma falhar ou bater no limite, a próxima responde e o Jarvis
  avisa a troca; sem ordem montada, vale o comportamento antigo (escolhida
  + reserva só no Gemini, nunca outro pago em silêncio). Tempo total da
  cadeia limitado para não travar em PC fraco. A voz continua Gemini Live.

## [0.30.0] - 2026-12-16

- **FFmpeg embutido**: o instalador (Windows) e o pacote (Linux) trazem o
  FFmpeg estático livre (GPLv3, licença junto) — criar e editar vídeo
  funciona **sem instalar nada**.
- **Barrinha estilo Kobi por padrão**: o Jarvis já nasce como barrinha no
  topo; passar o mouse mostra tudo, tirar volta. Desligar é opção nas
  Configurações (não vem ativa).
- **Pessoinha editável**: roupinha (moletom/camisa/terno/herói + cor),
  cabelo (espetado/liso/cacheado/boné/careca), tom de pele e jeito de
  gesticular (animado/calmo/engraçado), com braços que acenam.

## [0.29.0] - 2026-12-16

- **Criar vídeo de verdade**: a aba Vídeo renderiza o MP4 animado (boneco +
  robozinho com boca mexendo, legenda marca-texto, narração com vozes do
  Google, música gerada local), mostra na tela com player, botão **Baixar**,
  capa e o roteiro visível. Nova ferramenta `criar_video_animado` para pedir
  por voz — nunca mais só roteiro.
- **Sem Habilidades/estrelinha** na janela; **Calendário** agora mora nas
  Configurações.
- **Barrinha no topo** (Ctrl+B ou Configurações > Geral): o Jarvis vira uma
  barrinha centralizada no topo; passar o mouse cresce, tirar volta.
- **Puxar assunto**: quieto por uns minutos, ele puxa conversa leve
  (desligável nas Configurações ou falando "para de puxar assunto").
- Temas novos (Mordomo de ferro, Oceano), perfis de voz novos (Mordomo de
  ferro, Criador animado, Voz de cinema) e visual **Pessoinha** (olhos que
  piscam e boca que mexe quando fala). 241 funções.

## [0.28.0] - 2026-12-16

### Adicionado

- **Visão de tela leve**: com a permissão "Ver a tela" ligada (engrenagem >
  Permissões, começa desligada), o Jarvis captura um quadro só, na hora do
  pedido, reduzido (~1024px), pra responder sobre o que está na tela.
  Nada contínuo, nada salvo em disco, parado não gasta RAM. Selo "vendo sua
  tela" aparece na janela e no minimizado durante a captura.
- Confirmação antes de ação arriscada ou sem volta reforçada.

## [0.27.0] - 2026-12-16

### Mudado

- **Minimizado no canto**: botão Minimizar vira orbe flutuante no canto
  superior direito, sempre por cima, mostrando o estado; clique expande.
- **Ouvido bem mais sensível**: ganho automático (voz baixa sobe até 4x sem
  estourar, ruído de fundo não é amplificado), detecção de início de fala
  mais sensível e pausa maior antes de responder.
- **Área de Conexões removida** da janela; o calendário próprio embutido é
  o que vale (dados já configurados não foram apagados).
- **Aba Vídeo** organizada: só editar vídeo (quiz de botões) e criar vídeo
  com IA; desenho/imagem saíram da tela.

## [0.26.0] - 2026-12-16

### Adicionado

- **Abinhas no topo da janela**: Início, **Calendário**, **Criar** e
  **Habilidades**, organizadas e bonitas nos 7 temas.
- **Calendário próprio embutido, sem login**: marcar reuniões e compromissos,
  criar/editar/apagar, visão mês/semana/dia, lembretes que apitam, repetições
  (diária/semanal/mensal/anual), busca e importar/exportar ICS. Salvo no
  computador e preservado nas atualizações. A agenda conectada em Conexões
  continua entrando junto nos próximos compromissos.
- **Criação para quem desenha**: desenho gerado por código, paleta de cores,
  ideia detalhada passo a passo, edição de imagem (filtros, texto) e capa
  com título grande.
- **Editor profissional de vídeo**: quiz de botões (objetivo, legenda
  marca-texto/karaokê/bloco, motion com texto atrás da cabeça, ritmo, cor
  viva, música, qualidade, capa), storyboard antes do render, 3 variantes de
  gancho, legenda marca-texto palavra a palavra, edição completa com o
  FFmpeg gratuito (pausas apertadas, cor HDR viva sem lavar, voz tratada,
  música com ducking, loudnorm −14 LUFS, capa e auditoria) e slideshow.
- **Produtividade**: notas, diário pessoal, rotinas próprias, textos
  copiados guardados, catálogo de habilidades, plano do dia, backup dos
  dados e sorteio de decisão.
- Agora são **238 funções**, todas grátis, Windows e Linux.

## [0.25.0] - 2026-12-13

### Mudado

- **Interface reorganizada e mais bonita**: a aba **Conexões** virou cartões
  por categoria (Inteligências, Câmera/áudio/tradutor, Casa e Alexa,
  E-mail/agenda/cidade, Dispositivos e favoritos), cada um com ícone,
  descrição curta e selo de status (conectado/não conectado); cada IA de
  texto tem seu cartão com nome, tipo (grátis/paga), status e botão de pegar
  a chave; os passo a passos longos ficaram recolhidos em "Como conectar".
  Abas das configurações com ícones, campos alinhados em grade, botões e
  chat por texto mais limpos, contraste conferido nos 7 temas de cor.
  Nenhuma função removida: continuam as **200 ferramentas**, Windows e Linux.

## [0.24.0] - 2026-12-13

### Adicionado

- **200 funções!** 50 funções novas e reais: WhatsApp honesto (abrir conversa
  com mensagem pronta pelo link oficial wa.me, gerar link, preparar resposta
  para colar e modelos de mensagem — sem envio automático), mudar tema de cor
  e visual por voz, utilidades (validar CPF/CNPJ, número romano, juros
  compostos, parcela, dividir conta), estudo (flashcards, plano de estudo,
  tabela periódica), produtividade (lista de tarefas), PC, acessibilidade
  (respiração e alongamento guiados, descrever imagem), internet (CEP, DDD,
  feriados, cotação de cripto, chuva nas próximas horas) e diversão (forca,
  quiz de capitais). Agora são **200 ferramentas**, todas grátis.
- **Linux**: o Jarvis funciona no Linux além do Windows — pacote portátil
  `Vertice-Linux-<versão>.tar.gz` nas Releases (extrair e rodar, sem root),
  dados em `~/.config/vertice`, câmera via OpenCV, abrir apps pelo menu
  (.desktop) e xdg-open, teclado/mouse via xdotool (X11; no Wayland ele
  explica o limite), bandeja, iniciar com o sistema, atalhos, lixeira
  freedesktop, confirmações com zenity/kdialog e atualização automática
  pelo pacote Linux com SHA-256.
- **Chat por texto** na janela principal: escreva para o Jarvis e leia a
  resposta na tela, sem precisar falar (acessibilidade para quem é mudo ou
  está sem microfone). As respostas também aparecem em texto sempre.
- **Temas de cores** da interface (azul Jarvis, verde, roxo, vermelho,
  dourado, rosa e claro) nas configurações ou por voz ("muda a cor pra
  roxo"), com a preferência salva.
- **Mais visuais do orbe e perfis de voz**: novos visuais e 12 perfis de voz
  prontos (voz do Gemini + estilo de fala), além das 30 vozes.

### Removido

- **Funções de comércio**: as 13 ferramentas de loja, a aba Comércios e o
  tutorial saíram. O contador de downloads foi para a aba Sobre. Dados
  antigos de `comercio.json` não são apagados, só não são mais usados.

## [0.23.0] - 2026-12-13

### Alterado

- **Comércio ficou grátis**: as 13 funções de loja (catálogo com preços,
  dados da loja, agenda de clientes, vendas/pedidos, caixa do dia, estoque
  com aviso de estoque baixo e respostas prontas para o WhatsApp) agora são
  gratuitas para todo mundo, sem ativação nenhuma — é só falar. Os dados já
  salvos em `%APPDATA%\Vértice\comercio.json` continuam valendo. A aba
  **Comércios** da engrenagem virou a tela dessas funções, com o tutorial
  completo e um indicador simples e honesto de uso: quantos downloads o
  instalador já teve (contagem pública das releases no GitHub, com cache
  local; sem internet, o número some em vez de ser inventado). Agora são
  **163 ferramentas**, todas grátis.

## [0.21.0] - 2026-12-13

### Adicionado

- **150 funções!** 24 funções novas: rotinas por voz (bom dia completo, modo
  estudo com bloco de notas + pomodoro, modo jogo que abre a plataforma e
  confere o PC, boa noite com os lembretes de amanhã), saúde do PC
  (processador, memória, disco e bateria), uso de disco, limpar temporários
  (só pastas temporárias, dizendo quanto liberou), medir a velocidade da
  internet de verdade, programas que mais usam memória, manchetes de
  tecnologia, taxa Selic do Banco Central, tocar música (busca no Spotify),
  abrir WhatsApp Web, Gmail e Maps, nascer/pôr do sol, qualidade do ar,
  quiz rápido, fato do espaço, desafio fitness leve, receita rápida com o
  que tem em casa, ideia de desenho, fase da lua e gerador de nick.
  Agora são **150 ferramentas** na lista fechada, com as mesmas permissões
  (tudo começa desligado).

### Corrigido

- **Câmera leve para PC fraco**: o padrão agora é o modo **Leve** (captura
  640x480, prévia pequena a ~10 quadros por segundo, envio de 512 px), que só
  melhora a qualidade se o computador aguentar e reduz na hora se começar a
  travar. Quadro atrasado é descartado em vez de enfileirar, e a prévia na
  janela tem limite de desenho. Quem tem PC forte pode trocar para **Normal**
  na engrenagem › Conexões › Qualidade da câmera. Mesma privacidade: nada é
  gravado nem salvo.

## [0.20.1] - 2026-12-13

### Revertido

- **A atualização 0.20.0 foi retirada** por decisão do criador: esta versão
  volta a ser exatamente como a 0.19.0 (126 ferramentas, controle do PC),
  sem IA local e sem planos Grátis/Pro. O número é
  0.20.1 só para quem já tinha atualizado receber a reversão pelo botão
  "Atualizar agora". Nada dos seus dados é apagado.

## [0.19.0] - 2026-12-12

### Adicionado

- **Controle do PC: o Jarvis agora digita pra você** (atrás da permissão
  "Abrir, fechar e controlar programas", desligada por padrão): peça
  "abre o bloco de notas e digita minha lista" que ele abre o programa,
  espera a janela, clica nela e digita o texto exato, com acentos.
  Também digita na janela já aberta, aperta atalhos seguros de uma lista
  fechada (enter, esc, tab, ctrl+s, ctrl+c, ctrl+v, ctrl+z, alt+tab,
  win+d...), move o mouse (centro, cantos ou porcentagens), clica
  (inclusive clique duplo e botão direito) e rola a página. Programas
  para abrir e digitar: bloco de notas, wordpad, calculadora e navegador
  (digita na barra de endereço, sem apertar Enter sozinho). Nada de
  terminal nem atalhos perigosos (Alt+F4, Win+L e afins ficam de fora).
  Agora são **126 ferramentas** na lista fechada.

## [0.18.0] - 2026-12-12

### Adicionado

- **14 funções novas de diversão e utilidades** (tudo local, sem internet):
  contar história curta, gerador de apelido, sortear times, calculadora de
  gorjeta, número por extenso, jogo de adivinhar o número (1 a 100, com
  dicas), verdade ou desafio leve, frase do dia, horóscopo divertido (só
  brincadeira), nome de pet, rimas, conversor de tempo, números primos e
  emoji do dia. Agora são **120 ferramentas** na lista fechada.
- **Resposta fixa sobre o dono/criador**: perguntando "quem é seu dono?" ou
  "quem te criou?", o Jarvis responde sempre a mesma frase, igual para todas
  as pessoas: "Meu dono e criador é o Theo Marques Melo, o Thx, um
  programador de 13 anos que me criou."

### Garantido

- **Atualizar não apaga nada seu**: memória, preferências, finanças, chave do
  Google e conexões (e-mail, agenda, IAs, Alexa) ficam na sua pasta de dados
  e o instalador/atualizador não mexe nela. Só a desinstalação manual
  pergunta se quer apagar, com "Não" já escolhido.

### Removido

- **Seção Memória das configurações** (engrenagem › Geral): não dá mais para
  ver nem apagar a memória clicando na tela. A memória agora só muda
  conversando com o Jarvis: conte algo e ele guarda; peça "esquece..." para
  apagar; pergunte "o que você lembra de mim?" para ouvir a lista. As
  lembranças já guardadas continuam valendo normalmente.

## [0.17.0] - 2026-12-12

### Adicionado

- **30 funções novas de diversão e utilidades rápidas** (tudo local, sem
  internet): piada, charada, fato curioso, cara ou coroa, rolar dado,
  número aleatório, pedra-papel-tesoura contra o Jarvis, sorteio de nomes,
  trava-língua, frase motivacional, gerador de senha forte (só mostra, não
  salva), contar/inverter/transformar texto, soletrar, sortear cor, paleta
  de cores, idade exata, dias até uma data, dia da semana de uma data, IMC,
  regra de três, porcentagem, média de notas, tabuada, palavra em inglês do
  dia, ideias de nome de canal, desafio de vídeo, ideia "e se..." e bloquear
  a tela do Windows (essa pede a permissão de programas). Agora são **106
  ferramentas** na lista fechada.

## [0.16.0] - 2026-12-12

### Adicionado

- **Aba Conexões** na engrenagem: o lugar de conectar tudo, com passo a passo
  simples. Tudo começa vazio/desligado e as chaves ficam só no seu computador.
- **Outras IAs de texto, grátis e pagas**: além do Gemini, dá para conectar
  **Groq** e **OpenRouter** (grátis), **Ollama** (grátis, roda no seu PC),
  **OpenAI** e **Anthropic** (pagas) com a sua própria chave. A voz continua
  sendo o Gemini; o provedor escolhido escreve resumos, roteiros, dicas e
  quizzes. Se o provedor escolhido falhar, ele tenta o Gemini antes de desistir.
- **Modo Tradutor**: botão **Tradutor** no topo da janela (ou **Ctrl+T**, ou
  pedir por voz). Ligado, ele ouve e traduz a fala na hora, nos dois sentidos
  (português ⇄ inglês por padrão; idiomas mudam em Conexões). Desligar volta
  a conversar normalmente.
- **Controle financeiro simples**: "registra um gasto de 25 reais com lanche",
  "registra um ganho de 100", "como estão minhas finanças?", meta de economia
  e dicas seguras de dinheiro. Tudo guardado só no seu computador, sem conectar
  banco e sem prometer rendimento.
- **Alexa**: cadastre comandos em Conexões com a URL de gatilho do Voice Monkey
  (grátis) e fale "pede para a Alexa ligar a luz do quarto". Passo a passo na
  própria aba. Sem cadastro, ele explica o que falta em vez de fingir.
- **Agenda e e-mail**: compromissos do Google Calendar pelo link secreto iCal
  (só leitura) e leitura/resumo dos e-mails recentes via IMAP com senha de app.
  Ele nunca envia e-mail.
- **Aparelhos**: listar câmeras/microfones/alto-falantes, escolher qual câmera
  usar, acordar outro PC pela rede (Wake-on-LAN) e abrir a página de aparelhos
  da rede local.
- **Mais de 10 funções novas**: timer, cronômetro, lembretes, Pomodoro (foco),
  clima da sua cidade, notícias do dia, câmbio e conversor de moedas,
  calculadora, conversor de medidas, ditado salvo em arquivo, resumir o texto
  copiado, copiar texto, print da tela, descrever a tela, quiz e explicação de
  estudo, sites favoritos e resumo de **bom dia** (clima + notícias + lembretes).
- **30 vozes do Google** (eram 20): 10 vozes novas para escolher, com amostra
  gerada na hora como as outras.
- **Três visuais novos** (agora são 16): **Nebulosa**, **Cristal** e **Mar de Luz**.

### Melhorado

- **Câmera mais fluida**: prévia mais rápida e maior na janela, quadro melhor
  para o Gemini (até 768 px) com qualidade adaptativa, sem gastar mais cota
  (o envio continua ~1 quadro por segundo). Privacidade igual: desligada por
  padrão, nada gravado nem salvo, indicador visível.
- Visual geral da janela polido (botões do topo e nova aba no mesmo estilo).

### Notas honestas

- **OpenVoice/clonagem de voz não entrou**: ele não fala português (o TTS base
  não tem pt-BR), pesa centenas de MB e é lento sem placa de vídeo. Para falar
  com a sua voz clonada, continua valendo a voz personalizada do ElevenLabs.
  Em compensação, são 30 vozes do Google para escolher.
- Contas de IA (Groq, OpenRouter, OpenAI, Anthropic) geralmente pedem 18 anos:
  a chave deve ser de um responsável. O Jarvis nunca traz chave embutida.

## [0.15.0] - 2026-12-12

### Adicionado

- **Botão de mutar o microfone**: botão **Microfone** no topo da janela, ao
  lado do botão Câmera, com atalho **Ctrl+M**. Mutado, o botão fica vermelho
  escrito **Mutado** e o áudio do microfone **não vai** para a sessão (os
  quadros são descartados, não é só baixar o volume); o Jarvis continua
  falando e a câmera continua como estiver. Desmutar volta a ouvir na hora,
  sem reiniciar a sessão. O modelo é avisado em silêncio ao mutar/desmutar
  para não ficar esperando resposta, e a persona manda nunca fingir que
  ouviu com o microfone mutado. Começa aberto a cada abertura; esconder na
  bandeja e voltar respeita o estado escolhido. Diagnóstico em
  `logs\mute.log` (só eventos, nenhum áudio).
- **Quatro visuais novos** (agora são 13): **Onda Sonora** (`onda`, barras
  que dançam com a voz), **Aurora** (`aurora`, cortinas de luz colorida com
  estrelas), **Chuva de Código** (`codigo`, caracteres verdes estilo Matrix,
  com paleta própria `matriz`) e **Anéis de Energia** (`aneis`, anéis
  girando ao redor de um núcleo pulsante). Todos reagem a
  ouvindo/pensando/falando, aparecem na tela de escolha com prévia e
  descrição, a escolha salva vale na hora e respeitam
  `prefers-reduced-motion`.

## [0.14.0] - 2026-12-11

### Adicionado

- **O Jarvis enxerga pela webcam**: botão **Câmera** no topo da janela (e
  interruptor na engrenagem › Geral). Ligando, ele passa a ver você, quem
  estiver com você e o que você mostrar para a câmera — pergunte "o que você
  está vendo?" ou "olha isso aqui". A janela mostra uma **prévia pequena** do
  que ele está vendo, com indicador de câmera ativa, para você sempre saber.
  Os quadros vão para a conversa com o Gemini (~1 por segundo, pequenos),
  igual à voz.
- **Privacidade da câmera**: começa **desligada** e só liga quando você quer
  (a escolha fica salva). Nada é gravado nem salvo no computador. Escondido
  na bandeja ou fechado, a câmera desliga; ao voltar para a janela, religa
  se a sua escolha era ligada. Sem câmera no computador, ele avisa
  ("Não encontrei uma câmera neste computador") e continua só na voz.
- Nova dependência gratuita só no Windows: `pygrabber` (webcam via
  DirectShow, com `comtypes` e `numpy`) — bem mais leve que o OpenCV.
  Diagnóstico em `logs\camera.log` (sem nenhum quadro salvo).

## [0.13.3] - 2026-12-11

### Corrigido

- **Acordar com duas palmas não ficava na bandeja**: ligar o interruptor só
  valia depois de clicar em **Salvar e aplicar** — fechar o painel descartava
  a opção e o X encerrava o Jarvis. Agora o interruptor (e a sensibilidade)
  valem **na hora**, a bandeja sobe imediatamente e a tela confirma
  ("Pronto! Feche a janela no X e bata duas palmas") ou avisa o motivo se a
  bandeja não subir. A bandeja passou a confirmar que o ícone ficou visível
  de verdade, a escuta tenta abrir o microfone algumas vezes (a sessão de voz
  pode demorar a soltar) e tudo fica registrado em `logs\palmas.log` para
  diagnóstico. O instalador também passou a incluir explicitamente o backend
  do Windows do pystray.

## [0.13.2] - 2026-12-11

### Corrigido

- **Nome do criador**: o nome completo correto é **Theo Marques Melo** (Thx). A
  biografia na aba Sobre, o que o Jarvis sabe sobre o criador, o instalador e a
  documentação foram corrigidos.

## [0.13.1] - 2026-12-11

### Corrigido

- **Janela preta durante a atualização automática**: ao clicar em **Atualizar agora**,
  uma janela de console preta (com título parecido com `find "5604"`) aparecia na tela
  enquanto o ajudante esperava o Jarvis fechar. O ajudante agora é lançado com um
  console oculto herdado pelos comandos internos, então nenhuma janela aparece; a
  espera, os logs e a instalação silenciosa continuam iguais.

## [0.13.0] - 2026-12-11

### Adicionado

- **Acordar com duas palmas**: ligando na engrenagem › Geral, o Jarvis fica escondido na
  bandeja do Windows (perto do relógio) e, ao ouvir duas palmas, abre a janela já com a
  sessão de voz ouvindo — igual ao Jarvis do Homem de Ferro. Fechar a janela (X) esconde
  na bandeja; o menu do ícone tem **Abrir Jarvis**, ligar/desligar as palmas e **Sair de
  verdade**. Clicar no atalho de novo também mostra a janela escondida.
- **Privacidade da escuta**: a detecção das palmas é 100% local (transientes curtos de
  banda larga, com rejeição de fala, teclado, porta e ruído contínuo) — nada é gravado,
  salvo ou enviado, e o assistente de voz (que fala com o Google) fica **desligado**
  enquanto a janela está escondida. Sensibilidade ajustável (baixa/média/alta).
- **Iniciar com o Windows** (engrenagem › Geral): grava a chave `Run` do usuário atual
  (sem administrador, reversível) para o Jarvis já nascer escondido na bandeja, de
  prontidão. As duas opções começam **desligadas**.
- Novas dependências gratuitas só no Windows: `pystray` e `Pillow` (ícone da bandeja).


## [0.12.1] - 2026-12-11

### Corrigido

- **Atualização automática que fechava sem atualizar**: o instalador silencioso começava
  com o Jarvis ainda aberto e, por causa do `AppMutex`, desistia sem instalar nada e sem
  reabrir o programa. O instalador não usa mais `AppMutex` (o Restart Manager fecha o
  Jarvis aberto, instala por cima e reabre atualizado, preservando `%APPDATA%\Vértice`) e o
  aplicativo agora lança um ajudante destacado que espera o Jarvis fechar (até 30 segundos)
  antes de rodar o instalador. Cada tentativa grava diagnóstico em
  `%APPDATA%\Vértice\logs\atualizacao.log` (e o log do instalador em `instalador.log`).
  Ao clicar em **Atualizar agora**, o botão mostra "Baixando atualização…" desabilitado,
  sem clique duplo.

## [0.12.0] - 2026-12-11

### Adicionado

- **Biografia do criador**: a aba Sobre mostra quem criou o Jarvis — Theo Marques Melo (Thx),
  13 anos (faz 14 em 14 de fevereiro), gosta de programar e já fez cursos de programação,
  TEA nível 1, QI 128 — e o Jarvis sabe responder se perguntarem quem o criou.

- **Memória persistente**: o Jarvis guarda coisas simples que você conta (nome, cidade,
  gostos) em `%APPDATA%\Vértice\memoria.json` e lembra mesmo depois de fechar e abrir o
  programa. Novas ferramentas da lista fechada: `lembrar`, `esquecer` e `o_que_voce_lembra`
  (funcionam de cara, sem permissão de arquivos — só tocam a pasta de dados do próprio
  Jarvis). Na engrenagem › Geral › **Memória** dá para ver tudo que ele lembra e apagar um
  item ou tudo. Limites: até 100 fatos curtos; arquivo corrompido não quebra nada.
- **12 vozes novas do Google** (20 no total): Achernar, Algenib, Autonoe, Callirhoe,
  Enceladus, Gacrux, Iapetus, Laomedeia, Pulcherrima, Sadaltager, Sulafat e Umbriel. Ao
  clicar em **Ouvir** numa voz nova, a amostra é gerada na hora com o TTS do Gemini usando
  a sua própria chave e guardada em `%APPDATA%\Vértice\amostras\` para as próximas vezes
  (sem chave ou sem internet, o botão avisa em vez de sumir).

### Alterado

- **Design renovado** da janela e das configurações: cartões de vidro com brilho suave,
  cantos arredondados, abas em pílula, interruptores e botões mais refinados, faixa de
  atualização animada e barras de rolagem discretas — mesma identidade Jarvis (escuro,
  brilho ciano/verde), sem nenhuma URL externa na página.

### Adicionado

- **Atualização automática (0.11.0).** O programa instalado procura versão nova ao abrir
  (interruptor na engrenagem › Sobre › Atualizações, ligado por padrão) e avisa na janela;
  **Atualizar agora** baixa o instalador da release mais recente do repositório oficial
  (theo07119-beep/vertice), confere o SHA-256 publicado antes de executar qualquer
  coisa, instala em silêncio por cima e reabre já atualizado, preservando as
  configurações em `%APPDATA%\Vértice`. Na aba Sobre também há o botão **Verificar
  atualizações**. Rodando pelo código-fonte, nada é baixado. Vale a partir da 0.11.0:
  quem está na 0.10.0 instala esta uma vez pelo instalador e depois recebe as próximas
  sozinho.
- Versão 0.11.0 (`pyproject.toml` e `jarvis/__init__.py`).

- **Ferramentas de YouTube.** Seis ferramentas novas (todas começam desligadas, na permissão "Abrir sites, pesquisar e YouTube"): `ideia_video`, `titulo_video`, `roteiro_shorts`, `descricao_hashtags`, `abrir_youtube_studio` e `abrir_meu_canal` (abre o canal configurado na engrenagem › Geral › "Seu canal no YouTube"). O roteiro e as ideias podem ser salvos num `.md` novo com `create_text_file` (nunca sobrescreve).
- **Mais YouTube.** Três ferramentas novas na mesma permissão: `ideia_thumbnail` (5 textos curtos para thumbnail), `roteiro_video_longo` (roteiro de 8 a 10 minutos) e `planejar_semana` (plano de 1 semana: 3 Shorts + 1 vídeo longo).
- **Ferramentas gerais.** `resumir_texto` e `traduzir` (na permissão "Abrir sites, pesquisar e YouTube") e `anotar` (salva anotações com data e hora em `Documentos/Vértice/anotacoes.md`, acrescentando no final; exige Arquivos em "Ler e gravar").
- **Modo YouTube.** Opção nova na engrenagem › Geral: com ele ligado, o Jarvis responde já pensando no seu canal — ideias, títulos e roteiros de Shorts sem precisar pedir o modo. Vale depois de "Salvar e aplicar".
- **Guia do Jarvis** em `docs/guia/index.html`: passo a passo interativo para quem não programa,
  do download até a primeira conversa (instalação, aviso do Windows, chave grátis, primeira
  configuração, permissões, o que pedir e o que fazer se algo der errado).
- **Curso "Por dentro do Jarvis"** em `docs/curso/index.html`: 6 módulos interativos, em
  português e para quem não programa, mostrando como o Jarvis funciona por dentro (com
  animações, conversas entre as peças, código explicado e quizzes).
- README: seções "Curso: como o Jarvis funciona por dentro" e "Ideias para contribuir" (modo
  local com Whisper, Ollama e Piper).
- Log detalhado ao rodar pelo código: o que a pessoa disse, o que o Jarvis respondeu e cada ação
  com argumentos, resultado e tempo (`JARVIS_LOG_DETALHADO`).

### Corrigido

- O Jarvis abria a Calculadora (e outros apps modernos do Windows) mas não a via para listar ou
  fechar: a janela desses apps pertence ao `ApplicationFrameHost.exe`, que é protegido. Agora ele
  acha o processo real dentro da moldura.
- O Jarvis dizia "fechando" depois de já ter fechado; agora confirma no passado. Contas: ele faz
  a conta e diz o resultado.
- docs/ARQUITETURA.md: 17 métodos na ponte da janela, 6 passos no assistente e 5 abas.

## [0.9.0] - 2026-11-26

### Adicionado

- **Permissões.** Aba nova **Permissões** na engrenagem e um passo novo no assistente da
  primeira vez (agora são 6). **Tudo começa desligado**, inclusive para quem já usava o Jarvis.
  Arquivos em 4 níveis (Nenhum / Só ler / Ler e gravar / Ler, gravar e excluir — apagar continua
  pedindo o clique em "Sim"), mais Abrir e fechar programas, Abrir sites e pesquisar, Preparar
  e-mails e Outros discos. A checagem é feita na hora de cada ação e vale sem reiniciar. Lista
  "Sempre bloqueado" visível no painel.
- **Ler arquivos** (`read_file`): `.txt`, `.md`, `.csv`, `.log`, `.json`, PDF com texto, Word
  `.docx` e Excel `.xlsx`, até 25 MB e 20 mil caracteres. PDF escaneado é avisado.
- **Documento do Word** (`write_word_document`): cria um `.docx` novo (nunca sobrescreve) e
  abre no Word.
- **E-mail pronto para enviar** (`draft_email`): abre no programa de e-mail padrão ou como
  rascunho `.eml`. O Jarvis nunca envia.
- **Nunca fica mudo esperando:** se o Google não responder em 12 s depois da fala, ou a internet
  cair, o Jarvis toca uma fala já gravada ("Desculpe, estou tendo problemas com a sua
  internet...") na voz escolhida, no máximo uma vez a cada 30 s, e reconecta sozinho. Funciona
  sem internet. Se o ElevenLabs falhar, avisa com uma fala gravada e continua na voz do Google.
- Script `scripts/gerar_avisos_voz.py` para gerar as falas de aviso.

### Corrigido

- O Jarvis podia travar ao fechar microfone ou alto-falante com o driver preso; reabrir deixava o
  aparelho anterior aberto; um `print` com emoji em terminal sem UTF-8 derrubava a sessão; erro
  na janela durante uma queda matava o laço; conectar não tinha tempo máximo; ferramenta com erro
  inesperado não devolvia resposta à IA; reconexão podia entrar em laço rápido sem fim.
- Segurança (teste de ataque da rodada): PDF malicioso pequeno que prendia a CPU (agora a
  leitura tem prazo próprio e para de verdade); Word por caminho relativo podia escapar de
  "Outros discos"; texto de arquivo lido não pode mais mandar o Jarvis abrir dezenas de sites ou
  vazar conteúdo pelo endereço (sites só http/https, endereço e pesquisa com limite, no máximo 8
  ações por pedido, e a IA é instruída a tratar texto de arquivo como informação, nunca como ordem).

### Corrigido também

- **Chave nova do Google recusada.** As chaves criadas agora no Google AI Studio têm um ponto
  no meio e não começam com `AIza`; a tela de configuração dizia "Essa chave não parece
  completa" para todas elas. O formato novo é aceito (o antigo continua valendo) e também é
  apagado do log.
- **Jarvis mudo com o ElevenLabs.** Se o senhor interrompesse no meio de uma frase (ou o
  cliente do ElevenLabs desse um erro inesperado), a fila de áudio da frase nunca terminava e
  o Jarvis parava de falar até reiniciar. Agora a fila sempre fecha; erro inesperado cai para
  a voz do Google, como os outros erros do ElevenLabs.
- **Python 3.11.** Parar o assistente usava um parâmetro que só existe no 3.12
  (`shutdown_default_executor(timeout=...)`); no 3.11 o fechamento agora espera no máximo 3 s
  do mesmo jeito.

### Alterado

- README: seção **Permissões da chave do ElevenLabs** (Text to Speech e Voices: read, como
  liberar numa chave nova ou já existente) e três linhas novas em Problemas comuns.
- Mensagens que aparecem para a pessoa com acento e mais claras: perda de conexão ("Senhor,
  perdi a conexão. Tento de novo em 4 s…"), troca para a voz do Google, "O Jarvis já está
  aberto", chave ausente e criação do atalho.
- Persona: "assistente pessoal **de** {nome}".
- Vozes do Google mostram o gênero (ex.: "Masculina, grave e calma"), conferido na
  documentação oficial do Gemini TTS.
- Dependências com faixa de versão (`google-genai>=3.6,<4`, `httpx>=0.27,<1`,
  `pywebview>=5,<7`, `pyaudio>=0.2.14`, `python-dotenv>=1,<2`, `send2trash>=1.8,<3`),
  link do repositório no pacote e Python 3.13 nos classificadores.
- Limpeza interna: `config.pasta_usuario` usa a de `armazenamento`; removido o apelido
  antigo `orb_window._ApiJs`.

### Segurança

Correção das falhas encontradas no teste de ataque de 25/11/2026 (regras completas em
[docs/SEGURANCA.md](docs/SEGURANCA.md#regras-das-ferramentas)).

- **Abrir arquivo usa lista positiva** de documentos, fotos, áudio e vídeo (antes era uma
  lista de proibidos que deixava passar `.lnk`, `.url`, `.py`, `.msc`, `.iso`, `.docm`…).
- **Mover/renomear/copiar não troca a extensão** (`nota.txt` não vira `nota.cmd`) e não leva
  nada para o `AppData` (Menu Iniciar, pasta Inicializar) nem para o perfil do PowerShell.
- Nomes com ponto/espaço no fim, `:` (fluxo alternativo), nomes de dispositivo, nomes 8.3 e
  pastas `{CLSID}` são recusados.
- **Chaves não saem da pasta protegida**: a origem também é checada ao copiar, mover, abrir,
  listar e procurar; arquivos de senha (`.env`, `id_rsa`, `.pem`…) não são abertos, copiados
  nem movidos em pasta nenhuma; pastas com links ou com esses arquivos não são copiadas.
- **Caminhos de rede e de dispositivo** (`\\servidor\pasta`, `\\?\`, `\\.\`) são recusados, e
  variáveis (`%APPDATA%`) não são mais expandidas.
- **`open_app`** abre só os apps conhecidos ou atalhos do Menu Iniciar pelo nome; nunca
  executáveis do PATH/pasta atual nem `cmd`, `powershell`, `regedit`, `mshta`, `logoff`,
  `shutdown` e afins, mesmo com atalho (o alvo do `.lnk` é conferido).
- **`close_app`** exige 3 letras, casa por palavra inteira, pergunta quando casa mais de um
  programa, força só um por vez e protege o próprio Jarvis e mais processos do Windows.
- **Apagar**: nenhuma outra alteração de arquivo enquanto a janela está aberta; se o item mudar
  até o clique, nada é apagado; pendrive e rede (sem Lixeira) são recusados.
- Pastas pessoais inteiras (Documentos, Área de Trabalho, a pasta do usuário…) não são movidas
  nem apagadas.
- **Janela**: a ponte do pywebview não expõe mais `__globals__`/closures (a página não alcança
  o Python), `LINKS` é somente leitura e só abre `https://` da lista; o `orb.html` ganhou CSP.
- Cópia limitada a 2 GB / 20 mil itens; quando uma ação passa do tempo, o Jarvis avisa que
  ela pode ter terminado e pede para conferir antes de repetir.
- O log apaga o valor exato das chaves em uso, de qualquer formato.
- Build com versões fixas (`packaging/requirements-build.txt` + `pip check`); o instalador
  recusa `/DIR=` fora de `%LOCALAPPDATA%\Programs\Vertice` e o desinstalador não apaga pasta
  inesperada.

### Adicionado

- Atalhos falados **imagens**, **músicas** e **vídeos**.

## [0.8.0] - 2026-11-25

### Adicionado

- **Configuração pela janela.** Na primeira abertura (sem chave do Google em lugar nenhum), a
  janela mostra um assistente de 5 passos: boas-vindas, chave do Google (com link para criar a
  chave grátis e botão **Testar**), microfone (barra de volume e caixinha "Estou usando fone de
  ouvido"), personalizar (nome, voz e visual) e "Tudo pronto". O assistente de voz começa ao
  clicar em **Começar a usar**, sem reiniciar a janela.
- **Engrenagem** no canto superior direito, com 4 abas: **Geral** (nome, "Qual voz eu uso?",
  voz do Google, fone, visual), **Chave do Google** (mostra só `…abcd`, testa e troca a chave),
  **Voz personalizada (ElevenLabs)** (buscar vozes da conta ou colar o ID, testar com
  confirmação de gasto de créditos, voltar para a voz do Google) e **Sobre** (versão,
  repositório, pastas de configurações e logs). **Salvar e aplicar** reinicia a voz na hora.
- **8 vozes do Google** escolhíveis na janela (Charon, Puck, Kore, Fenrir, Aoede, Leda, Orus,
  Zephyr), cada uma com botão **Ouvir** que toca uma amostra.
- **Fonte de voz** (`fonte_voz` no `preferencias.json`): alterna entre a voz do Google e a do
  ElevenLabs sem apagar a chave do ElevenLabs.
- Aviso **"Atualizar chave"** na janela quando o Google recusa a chave; o assistente para em
  vez de ficar reconectando.
- Chaves salvas pela janela em `%APPDATA%\Vértice\.env` (`~/.config/vertice/.env` fora do
  Windows), com escrita atômica e só caracteres seguros.
- **Instalador para Windows** (`Vertice-Setup-<versão>.exe`): PyInstaller (pasta onedir, sem
  console) + Inno Setup 6, sem pedir administrador, em `%LOCALAPPDATA%\Programs\Vertice`, com
  atalhos na Área de Trabalho e no Menu Iniciar. O desinstalador pergunta antes de apagar as
  configurações. `packaging/build.ps1` gera tudo num comando e mostra o SHA-256.
- `scripts/gerar_amostras_voz.py`: gera as amostras das 8 vozes com o TTS do Gemini.
- Módulos novos: `controlador.py`, `armazenamento.py`, `verificacao.py`, `microfone.py`,
  `vozes.py` e `ui/api_config.py`.
- `CHANGELOG.md`, `SECURITY.md`, modelos de issue e testes automáticos no GitHub Actions
  (ruff + pytest em Windows e Linux, Python 3.12).

### Mudado

- `jarvis` (modo orb) **abre a janela mesmo sem chave**, para ela mesma pedir a configuração.
  Os modos `--modo voz` e `--modo texto` continuam exigindo a chave.
- Ordem de leitura das configurações: variáveis de ambiente > `.env` do projeto >
  `%APPDATA%\Vértice\.env`; para voz, nome e fone, depois disso vale a escolha da janela
  (`preferencias.json`) e, por fim, o padrão.
- No programa instalado não existe `.env` de projeto, e os logs ficam em
  `%APPDATA%\Vértice\logs\jarvis.log`.
- A janela recebe só uma ponte com 15 funções (`ponte_js`), e não o objeto da API inteiro.
- A pasta das configurações (`%APPDATA%\Vértice`) passou a ser protegida contra as ações da IA.
- O log apaga chaves de API de qualquer texto antes de gravar.
- `.env` lido à mão aceita UTF-8 com BOM, UTF-16 e ANSI (Bloco de Notas/PowerShell).
- **README reescrito**: caminho 1 (instalador, para leigos) e caminho 2 (código, Python 3.12);
  o `.env` virou a seção "Avançado (desenvolvedores)".
- `.env.example`: só a `GEMINI_API_KEY` vem ativa; todo o resto vem comentado, para não prender
  as escolhas feitas na janela.

### Corrigido

- Copiar o `.env.example` para `.env` prendia `JARVIS_VOZ` e `JARVIS_FONE` (o `.env` ganha da
  janela) e pulava o assistente de configuração. Agora a janela avisa quando o `.env` manda, e o
  `.env.example` não traz mais essas linhas ativas.

## [0.7.0] - 2026-11-25

### Adicionado

- Visual **Globo Cognitivo** (`cerebro`): globo de 760 pontos que se transforma num cérebro
  (dois hemisférios e cerebelo), com ligações e impulsos, e volta a ser globo. Paleta `aurora`.
- Visual **Galáxia Neural** (`galaxia`): galáxia espiral de três braços (820 pontos) que se
  fecha num cérebro e se abre de novo.
- Paleta **`nuvem`**, com as cores do ano de 2026: Transformative Teal (WGSN/Coloro) e Cloud
  Dancer (Pantone).

### Mudado

- A **Galáxia Neural** virou o visual padrão: a janela abre direto nela, sem tela de escolha;
  troca pelo botão "Trocar visual".
- Tela de escolha com 9 cartões.

## [0.6.0] - 2026-11-24

### Adicionado

- **Visuais escolhíveis**: 7 visuais para a janela (globo, córtex, reator, holograma, mapa,
  esfera, aura), tela "Escolha o visual do Jarvis" com prévia animada e botão "Trocar visual".
- Escolha salva fora do projeto, em `%APPDATA%\Vértice\preferencias.json`.
- `JARVIS_VISUAL` no `.env` para forçar um visual.
- Painéis com dados reais: conversa, volume do microfone, latência até cada resposta,
  ações executadas, linha do tempo dos estados, ranking de ferramentas.
- Eventos novos do assistente para a janela: `on_tool` e `on_latency`.

### Corrigido

- Visual Aura pesado: de ~40 ms para ~7 ms por quadro.

## [0.5.0] - 2026-11-23

### Adicionado

- Projeto reorganizado em pacote (`src/jarvis`), com o comando `jarvis`, testes com pytest,
  lint com ruff e documentação em `docs/`.
- Modo voz em tempo real com o Gemini Live, modo texto no terminal e lista fechada de ações
  no Windows (apps, sites, arquivos e pastas, Lixeira com confirmação manual).
- Janela animada (orb) com pywebview e atalho na Área de Trabalho (`jarvis --criar-atalho`).
- Voz opcional do ElevenLabs (o Gemini ouve e pensa, o ElevenLabs fala), com volta automática
  para a voz do Google se falhar.

[Não publicado]: https://github.com/theo07119-beep/vertice/compare/v0.8.0...HEAD
[0.8.0]: https://github.com/theo07119-beep/vertice/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/theo07119-beep/vertice/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/theo07119-beep/vertice/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/theo07119-beep/vertice/releases/tag/v0.5.0
