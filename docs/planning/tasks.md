# Task List — Treinador Local de Apresentações de TCC

Plano de execução em formato de checklist. Cada fase tem um **objetivo único**; sub-bullets são **critérios de aceite**. Tags `→ usa:` indicam qual skill de `.agents/skills` orienta a task.

---

## Princípio de design que rege todas as tasks visuais (ler antes)

As 4 skills de design empurram uma estética "agência Awwwards" com motion cinematográfico pesado. Este app tem uma diretriz superior: **a tela deve sumir da consciência durante a fala.** Resolução adotada — **dois regimes de motion**, e todas as tasks de UI abaixo respeitam isso:

- **Modo Ensaio (HUD ao vivo):** craft visual sim (tipografia, cor calibrada, espaçamento, `tabular-nums` nos timers, componentes táteis); motion **não** — apenas micro-transições de estado < 200 ms. Zero scroll-reveal, zero loops perpétuos, zero glass cinematográfico. Distração = falha crítica.
- **Modo Setup e Modo Relatório:** sem fala acontecendo → o craft de alto nível pode brilhar (Double-Bezel, reveals escalonados, tipografia expressiva).
- **Calibração da `taste-design`:** sobrescrevo os defaults da skill (Creativity 9 / Variance 8 / Motion 6) para um **instrumento de foco**: Density 4, Variance 3, Motion 2. Previsível e calmo > artístico e chamativo.

---

## Fase 0 — Fundação, decisões e design system

- [ ] **Configurar repositório e ambiente Python**
  - [ ] `pyproject`/`requirements`, venv, lock de versões
  - [ ] Verificar CUDA + GPU (torch enxerga a placa; `nvidia-smi` ok)
  - [ ] Instalar `faster-whisper`, `silero-vad`, `sentence-transformers`, `sounddevice`, `pymupdf`, `pywebview`, `uvicorn`/`websockets`
- [ ] **Validar backend de ASR por evidência (não por reputação)**
  - [ ] Gravar 2–3 min da própria voz (pt-BR) lendo trechos do TCC
  - [ ] Medir WER aproximado e latência: `large-v3-turbo` × `parakeet-tdt-0.6b-v3`
  - [ ] Decidir backend padrão; deixar a interface `transcribe_stream()` plugável
- [ ] **Criar `DESIGN.md` — fonte única da verdade visual** → usa: `taste-design`
  - [ ] Atmosfera: "instrumento clínico e calmo, foco de estúdio bem iluminado"
  - [ ] Paleta: bases neutras (Zinc/Slate), **1 acento** (saturação < 80%), **sem** roxo/neon, **sem** `#000000` puro
  - [ ] Tipografia: display + body sem-serifa com caráter (`Geist`/`Satoshi`/`Outfit`), **mono para todos os números** (timers, similaridades) com `tabular-nums`; `Inter` banido
  - [ ] Tokens de espaçamento, raios, sombras tingidas ao fundo
  - [ ] Lista explícita de anti-padrões (a parte que torna o resultado premium)
  - [ ] Calibração instrumento: Density 4 / Variance 3 / Motion 2 (justificado pela diretriz de não-distração)

---

## Fase 1 — O núcleo headless (o coração, sem UI)

> Provar o motor de comparação semântica **antes** de qualquer pixel. Testar com áudio gravado.

- [ ] **Parser do `roteiro.md`** → tópicos, variações (`|`), peso (`!`), índice de slide
- [ ] **Pré-computar embeddings dos tópicos** (uma vez, cacheado; prefixos `query:`/`passage:` do e5)
- [ ] **Captura de áudio** 16 kHz mono, frames de 32 ms (`sounddevice`, buffer circular)
- [ ] **Silero VAD** gateando o ASR (descarta silêncio)
- [ ] **ASR streaming** `faster-whisper` + política **LocalAgreement-2** (confirma prefixo estável)
  - [ ] Latência de token confirmado medida < 1,5 s
- [ ] **TranscriptBuffer** acumulando texto confirmado por slide
- [ ] **SemanticMatcher incremental** (o coração)
  - [ ] Embeddar **só** sentenças novas; comparar **só** com tópicos não cobertos
  - [ ] Regra de cobertura: `sim ≥ τ_alta` (1 sentença) ou `sim ≥ τ` (2 sentenças) — "LocalAgreement semântico"
  - [ ] Detecção de **desvio** (máx-sim < `τ_baixa`) e de **cobertura superficial** (sim em `[τ, τ+0,05]` ou tempo de fala < mínimo)
- [ ] **StateStore** (cobertura, tempos, desvios, aderência agregada)
- [ ] **Harness de teste headless** rodando sobre um áudio gravado, imprimindo a evolução do estado
  - [ ] Marco crítico: o núcleo funciona ponta-a-ponta sem UI

---

## Fase 2 — Shell da aplicação e design system aplicado

- [ ] **Janela `pywebview` + ponte WebSocket** (backend empurra apenas deltas de estado, ~10 Hz)
- [ ] **Implementar tokens do `DESIGN.md`** em CSS (fontes, paleta, espaçamento, raios, `tabular-nums`) → usa: `high-end-visual-design`
  - [ ] Carregar fontes premium localmente (offline-first; sem CDN obrigatório)
  - [ ] Banir defaults: nada de Inter, `#000`, sombras pretas genéricas, borda 1px cinza
- [ ] **Renderizar páginas do PDF** (`PyMuPDF` → imagem por slide) e navegação (setas)
- [ ] **Arquitetura de layout da tela de ensaio** (assimétrica, respirável): painel do slide dominante + trilha de tópicos lateral + timers + medidor de aderência → usa: `high-end-visual-design` (variante **contida**)
  - [ ] `min-h-[100dvh]` (nunca `h-screen`); container com max-width; grid, não math de flex

---

## Fase 3 — HUD ao vivo (regime de baixa distração)

> Aqui a skill de motion é deliberadamente **segurada**. Craft sim, espetáculo não.

- [ ] **Trilha de tópicos** com transições de estado: aberto → coberto → (aviso) superficial
  - [ ] Transição de cor < 200 ms, easing suave; **sem** entrada escalonada, **sem** loop perpétuo
- [ ] **Medidor de aderência** categórico: verde / amarelo / vermelho (não um número gritando)
- [ ] **Timers** do slide e total com `tabular-nums` (sem "pulo" de largura dos dígitos)
- [ ] **Flash discreto de desvio** quando a fala sai do assunto por tempo prolongado
- [ ] **Atalhos de teclado:** setas (slide), espaço (iniciar/pausar), foco visível em tudo
- [ ] **Auditoria anti-distração:** revisar a tela contra a diretriz — qualquer animação que puxe o olho durante a fala é removida

---

## Fase 4 — Relatório final (regime expressivo permitido)

> Sem fala acontecendo → o craft de alto nível pode aparecer.

- [ ] **Gerar dados do relatório:** cobertura por slide/global, tópicos esquecidos, superficiais, desvios, distribuição de tempo, duração total
- [ ] **Observações no padrão problema + evidência + recomendação** (ex.: "Slide 4 — 'Limitações' não detectado; sim. máx 0,41 < 0,62; mencione X")
- [ ] **Design da tela de relatório** → usa: `high-end-visual-design`
  - [ ] Cards Double-Bezel (casca externa + núcleo interno, raios concêntricos)
  - [ ] Reveals escalonados na entrada das seções (aqui é bem-vindo)
  - [ ] Gráfico de tempo/slide e medidor de cobertura com tipografia expressiva
  - [ ] **Sem dados inventados** — só métricas reais do ensaio; placeholders explícitos se faltar
- [ ] **Exportar relatório** em Markdown/HTML local

---

## Fase 5 — Evolução e persistência

- [ ] **Log por ensaio** em `runs/AAAA-MM-DD_HHMM.json` (cobertura, tempos, desvios, transcrição)
- [ ] **Índice de evolução** com tendências (cobertura média ↑? tempo convergindo ao alvo? menos desvios?)
- [ ] **Bloco de evolução no relatório** mostrando deltas vs. ensaios anteriores
  - [ ] Visualização de tendência → usa: `high-end-visual-design` (gráfico calmo, sombra tingida, sem neon)

---

## Fase 6 — Estados, acessibilidade e polimento

- [ ] **Estados vazios / carregando / erro** → usa: `taste-design`
  - [ ] Vazio: "carregue um PDF e um `roteiro.md`" como composição guiada (não "sem dados")
  - [ ] Carregando: **skeleton** com a forma do layout enquanto o modelo sobe (sem spinner genérico)
  - [ ] Erro acionável e inline: sem microfone, sem CUDA, PDF inválido (sem `alert()`, sem "Oops!")
- [ ] **Calibração de limiares com ensaios reais** + **slider de sensibilidade** (desloca `τ` global)
  - [ ] Anotar manualmente 3 ensaios; ajustar até falso-negativo de cobertura < 10%
- [ ] **Revisão de acessibilidade e UI guidelines** → usa: `web-design-guidelines`
  - [ ] Buscar guidelines atuais e revisar o HTML/CSS; corrigir achados `arquivo:linha`
  - [ ] Foco de teclado visível, alvos de toque ≥ 44px, contraste, HTML semântico
- [ ] **Passe de redesign / upgrade premium** → usa: `redesign-existing-projects`
  - [ ] Auditar a UI atual contra padrões genéricos de IA; aplicar upgrades sem quebrar função
  - [ ] Ordem de impacto: fontes → cor → estados hover/active → layout/espaçamento → componentes → estados → tipografia fina

---

## Fase 7 — Verificação final

- [ ] **Latência medida vs. alvos:** token confirmado < 1,5 s; atualização de cobertura < 200 ms
- [ ] **Acurácia de cobertura** validada (3 ensaios anotados à mão vs. detecção automática)
- [ ] **Guardrails de recurso:** VRAM < 4 GB; UI sem travadas em 10+ min de fala contínua
- [ ] **Dry-run real:** ensaiar uma apresentação de TCC completa de ponta a ponta
- [ ] **Checklist anti-distração** final do Modo Ensaio + checklist pré-output das skills visuais nas telas de Setup/Relatório

---

## Resumo das skills por fase

- `taste-design` → **Fase 0** (DESIGN.md, fonte da verdade) e **Fase 6** (estados vazio/loading/erro)
- `high-end-visual-design` → **Fases 2–5** (craft das telas; expressivo no Relatório, contido no HUD)
- `web-design-guidelines` → **Fase 6** (compliance e acessibilidade)
- `redesign-existing-projects` → **Fase 6** (auditoria e upgrade premium pós-MVP)

> **Regra de ouro do projeto:** se uma decisão visual conflita com a não-distração durante o ensaio, a não-distração vence. As skills servem ao produto, não o contrário.
