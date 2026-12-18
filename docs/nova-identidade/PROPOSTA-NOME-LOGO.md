# Nova identidade do assistente do Theo — propostas (aguardando escolha dele)

Regra: nome/logo próprios, sem copiar Jarvis/Ultron/Kobi. Vídeos futuros usam o escolhido.

## Opções de nome
1. **NEXO** — ligação entre Theo e PC. Curto, fácil de chamar por voz ("Nexo, abre..."). Logo: N formado por dois nós ligados, verde-limão no preto.
2. **ORBE** — a bolinha/ilhinha no topo da tela. Logo: círculo com anel orbital e ponto central.
3. **VÉRTICE** — ponto mais alto, cara de tecnologia. Logo: V angular com ponto de luz no topo.
4. **THX-1** — direto da marca Thx. Logo: T com circuito. (Mais preso ao canal; app é genérico pra outras pessoas.)

Recomendação: **NEXO** — genérico pra qualquer usuário, fácil de falar, logo simples de animar nos vídeos.

## Arquivos de logo (SVG, editáveis)
- logo-nexo.svg / logo-orbe.svg / logo-vertice.svg nesta pasta.

## Funções do Reel DhESBxyBZ7x (Open Ultron) — o que entrou / já tinha / fora
- Chamar pelo nome: parcial — palmas + nome no chat; wake word contínua consumiria RAM/bateria no PC fraco, fora por enquanto.
- Só obedece a voz do dono (ler 3 frases): NOVO `src/jarvis/voz_dono.py` — perfil leve, sem salvar áudio, desligado por padrão, trava de conveniência (não é segurança de banco).
- Confirmar "sim" em ação importante: NOVO `src/jarvis/confirmacao.py` (WhatsApp já tinha; agora genérico).
- Abrir programas, agenda, e-mails, ver tela e explicar: já tinha (apps, calendário embutido, e-mail, ver_tela sob demanda).
- Grátis/sem programar: já é (instalador + chave grátis do usuário). NÃO é local (decisão do Theo): cérebro via nuvem/API — Gemini e outras IAs configuráveis com fallback; nada de modelo pesado no PC fraco.
