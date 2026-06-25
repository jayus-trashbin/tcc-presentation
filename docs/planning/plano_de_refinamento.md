# Plano de Refinamento — Treinador Local de Apresentações de TCC

> Documento de engenharia baseado em **auditoria do código real** (≈2.735 linhas em `src/` + `tests/`), não em suposições. Cada problema cita evidência (`arquivo:linha`). O objetivo: levar o projeto de "protótipo funcional avançado" a **impecável e pronto para uso real**, integrando as 7 skills de `.agents/skills` — em especial as novas **`minimalist-ui`**, **`usability-psychologist`** e **`aesthetic-usability`**.

**Princípio que rege o plano:** corrigir o que está quebrado antes de adicionar o que falta; refinar o núcleo semântico antes de polir pixels; toda decisão visual serve à não-distração durante o ensaio.

---

## 0. Sumário executivo

O projeto já tem um esqueleto **forte e real**: pipeline de áudio→VAD→ASR(LocalAgreement-2)→matcher semântico→state store, servidor WebSocket, UI de 3 telas (Setup/HUD/Relatório) com Double-Bezel, persistência JSON, evolução histórica e testes para 4 módulos. O `DESIGN.md` existe e é coerente.

Mas há **5 bugs bloqueantes ou de alto impacto**, **lacunas no coração semântico** (tempo por tópico, desvio com falso-positivo, segmentação dependente de pontuação), **gargalos de tempo real** (WebSocket sem throttle, DOM recriado a cada tick, áudio re-transcrito por inteiro), **dívidas de usabilidade graves** (caminho de arquivo digitado à mão, emojis proibidos pelo próprio DESIGN.md, foco/ARIA ausentes) e **ausência de empacotamento** (sem `requirements.txt`, README, config central ou projeto-exemplo).

O plano organiza tudo em **6 ondas priorizadas (P0→P5)**. P0/P1 deixam o sistema correto e fluido; P2/P3 elevam núcleo, usabilidade e design ao nível "impecável"; P4/P5 entregam completude e "abrir e usar".

---

## 1. Estado atual — inventário avaliado

| Arquivo | Linhas | Estado | Avaliação curta |
|---|---|---|---|
| `src/core/audio.py` | 117 | Bom | Mic + File sources OK; `FileSource` exige 16 kHz exato (sem resample). |
| `src/core/parser.py` | 92 | Bom | `## Slide N`, `-`/`*`, `!` peso, `|` variações, `#` comentário. Falta tempo-alvo por slide. |
| `src/core/asr.py` | 95 | Funcional, frágil | LocalAgreement-2 por prefixo; **re-transcreve o buffer inteiro a cada passo** (latência cresce). |
| `src/core/matcher.py` | 73 | Bom | e5-small, prefixos `query:`/`passage:`, cosseno por variação. Limpo. |
| `src/core/state.py` | 284 | Núcleo, com lacunas | `duration_spoken` nunca incrementado; relatório com **emojis**; limiares hardcoded. |
| `src/core/pipeline.py` | 264 | Núcleo, com lacunas | `_notify_state()` **sem throttle**; desvio com falso-positivo; segmentação só por pontuação. |
| `src/server.py` | 351 | Funcional, com bug | **`Optional` não importado** (quebra import); `calibrate` é no-op; vazamento de pipeline. |
| `src/ui/index.html` | 512 | Avançada, com bugs | `</div>` faltando; play/next mesmo glifo; lista recriada por tick; caminhos digitados. |
| `src/ui/index.css` | 611 | Boa | Tokens Zinc, Double-Bezel, `tabular-nums`. Conflita com `minimalist-ui` (pills, dark). |
| `DESIGN.md` | — | Bom | Coerente; **proíbe emojis** (violado no código). Não cita as novas skills. |
| `tests/` | 4 arquivos | Parcial | matcher/parser/pipeline/state. Falta asr, audio, server, e2e, latência. |
| Raiz | — | Incompleta | Sem `requirements.txt`, README, config, `runs/`, projeto-exemplo. |

---

## 1.5 — REQUISITO NOVO: formato de roteiro real (repriorização)

> O usuário forneceu seu formato real (`ROTEIR_1.MD`). **O `parser.py` atual é incompatível com ele.** Especificação completa em **`especificacao_roteiro.md`** — esta seção apenas integra a consequência ao plano.

Realidade do formato (vs. o que o parser espera hoje):

| Parser atual espera | Roteiro real do usuário |
|---|---|
| `## Slide N` + bullets `-` (tópicos curtos) | `**▶ Slide N · Título** · *~tempo*` + **parágrafo de prosa** |
| 1 forma por tópico (`|` variações) | **3 versões completas** (Formal/Didático/Direto) do mesmo conteúdo |
| Sem tempo-alvo | **Metas de tempo embutidas** (`~1min20`, faixas de relógio) |
| 1 slide = 1 página | **Faixas de slide** (`Slides 6–7`, `8–9`, `14–15`) |

Decisões do usuário (definem o coração): **juntar as 3 versões** (qualquer estilo conta) e **as 3 pontuam**. Implementação: derivar **ideias-chave por slide** agrupando as sentenças das 3 versões (clustering por similaridade); cada ideia = 1 ponto com até 3 fraseados (= `Topic.variations`, que o matcher já consome); números/códigos viram pontos de **peso alto**.

Impacto na prioridade — **sobe para P1 (o app hoje não lê os arquivos reais do usuário):**

- [ ] **P1 — Reescrever `parser.py`** para a gramática do formato real (ver `especificacao_roteiro.md §2–§3`).
- [ ] **P1 — Módulo de ingestão `keypoints.py`** (segmentação → embeddings → clustering → fatos → `KeyPoint`s).
- [ ] **P1 — Normalização numérica PT-BR** (palavras↔dígitos) na referência e na transcrição (senão "70%" falado não casa com "setenta por cento").
- [ ] **P2 — Tempo vs. alvo** a partir das metas do roteiro (ao vivo + relatório) — substitui o item §12 "tempo-alvo por slide" (agora já vem do arquivo).
- [ ] **P2 — Mapeamento página↔bloco por faixa** (`6–7`, `8–9`, `14–15`).
- [ ] **P3 — Seletor de versão** na UI só para exibir o texto-guia (a cobertura usa as 3 de qualquer modo).

> Nota: `matcher.py` permanece inalterado — recebe os `KeyPoint`s derivados como tópicos com variações. O esforço concentra-se em parsing + ingestão, não no comparador.

---

## 2. Onda P0 — Bugs bloqueantes (corrigir primeiro)

> Sem isto, o app não roda de forma confiável. Todos com evidência.

- [ ] **`Optional` não importado quebra `server.py`** — `src/server.py:75` usa `-> Optional[dict]`, mas não há `from typing import Optional`. Em Python 3.13 a anotação é avaliada na definição → `NameError` no import do módulo.
  - Correção: `from typing import Optional` (ou `from __future__ import annotations` no topo).
- [ ] **`</div>` faltando na tela de Relatório** — balanço em `index.html` = **50 abertas / 49 fechadas**; o card "Desvios de Assunto" (`index.html:162–167`) não fecha `report-summary-cards` (aberto em `:149`). Resultado: seções de evolução e detalhe aninham dentro do grid de resumo, quebrando o layout.
  - Correção: adicionar `</div>` após o terceiro card.
- [ ] **Play e Next usam o mesmo glifo `▶`** — `index.html:89` (play) e `:90` (next) são idênticos; usuário não distingue as ações.
  - Correção: substituir por ícones SVG distintos (ver §8, `minimalist-ui`).
- [ ] **Slider de sensibilidade não faz nada** — `server.py:215` (`calibrate`) apenas dá `tick()`; os limiares `tau`/`tau_alta` são hardcoded em `state.py:113–114`. O controle existe na UI (`index.html:485`) mas é inócuo.
  - Correção: aplicar o deslocamento global de `τ` no `StateStore` (ver §6).
- [ ] **Vazamento de pipeline/VRAM ao recarregar projeto** — cada `load_project` cria novo `PresentationPipeline` (novo `WhisperModel` em GPU) em `server.py:166` sem liberar o anterior; "Novo Ensaio" (`index.html:473`) não reseta o servidor. Segundo carregamento pode dar OOM.
  - Correção: `pipeline.stop()` + `del`/`gc.collect()` + `torch.cuda.empty_cache()` antes de recriar; idealmente reusar modelos já carregados.

---

## 3. Onda P1 — Correção de lógica do núcleo

> O coração precisa estar *correto*, não só rodando.

- [ ] **Desvio com falso-positivo** — em `pipeline.py:119–165`, `max_sim_overall` é calculado **só sobre tópicos não cobertos**. Se o apresentador aprofunda um tópico **já coberto**, a similaridade aos não cobertos é baixa e a fala é marcada como desvio (`pipeline.py:163`).
  - Correção: calcular similaridade do desvio contra **todos** os tópicos do slide (cobertos + não cobertos) e, idealmente, slides adjacentes; só sinalizar desvio se a fala não casa com *nenhum*.
- [ ] **Desvio nunca checado após cobertura completa** — `pipeline.py:133–135` retorna cedo quando não há tópicos abertos; o próprio comentário admite "check for general deviations". Em slides totalmente cobertos, divagações deixam de ser detectadas.
  - Correção: separar "matching de cobertura" de "detecção de desvio"; rodar desvio sempre.
- [ ] **`duration_spoken` nunca incrementado** — definido em `state.py:22` e citado em `_update_timers` (`state.py:74–77`) mas nunca somado. Logo, "superficial por tempo de fala < 8 s" (previsto no plano) **não existe**; só há superficial por faixa de similaridade (`state.py:127`).
  - Correção: atribuir tempo falado ao tópico de maior similaridade da sentença corrente e acumular; usar no critério superficial e no relatório.
- [ ] **Segmentação de sentença depende de pontuação do Whisper** — `pipeline.py:22` só fecha sentença em `.?!`. Fala longa sem pontuação não dispara matching até o fim do segmento (VAD `end`).
  - Correção: fallback por tempo/contagem de palavras (ex.: flush a cada N palavras confirmadas ou T segundos sem pontuação).
- [ ] **Limiares duplicados e dispersos** — `0.40` em `pipeline.py:163`; `0.62`/`0.72` em `state.py:113–114`. Sem fonte única → calibração inconsistente.
  - Correção: criar `src/core/config.py` (dataclass) com `tau`, `tau_alta`, `tau_low`, `min_dwell_s`, cadências, DPI, modelos, device. Todos os módulos leem dela.
- [ ] **Calibração funcional** — ligar o slider a `config.tau` (e derivar `tau_alta = tau + 0.10`), reavaliando estados de tópicos do slide atual ao mover. Persistir o valor escolhido (ver §14).

---

## 4. Onda P1 — Robustez e ciclo de vida

- [ ] **Erro de microfone não chega à UI** — `MicrophoneSource.start()` (`audio.py:30`) pode lançar (sem dispositivo); a exceção em `pipeline.start()` não é capturada nem enviada como `error`.
  - Correção: try/except em torno de `audio_source.start()`; emitir `{type:"error"}` acionável ("Microfone não encontrado…"), conforme DESIGN.md §4D.
- [ ] **OOM/erro de GPU em runtime** — sem tratamento; hoje só há fallback no *load* (`asr.py:12–16`).
  - Correção: capturar exceções de inferência, degradar (ex.: sugerir `large-v3` → `small`) e avisar a UI.
- [ ] **Ciclo de vida do pipeline global** — `pipeline` é global (`server.py:19`); cargas concorrentes podem competir. Sem máquina de estados explícita (IDLE/LOADING/READY/RUNNING/FINISHED).
  - Correção: encapsular num gerenciador de sessão com estados e locks; recusar comandos inválidos com mensagem clara.
- [ ] **Validação PDF × roteiro** — nº de páginas do PDF e nº de slides do roteiro podem divergir; hoje passa silencioso e desalinha tópicos.
  - Correção: ao carregar, comparar contagens e avisar ("PDF tem 12 páginas, roteiro descreve 10 slides"); permitir continuar.
- [ ] **Render de PDF bloqueante** — `render_pdf_slides` (`server.py:47–73`) renderiza todas as páginas a 150 DPI em base64 dentro do handler WS, sem progresso.
  - Correção: renderizar a página atual primeiro (uso imediato), demais em background; enviar progresso para a UI.

---

## 5. Onda P1 — Performance e tempo real

> A diretriz é "tempo real imperceptível". Três pontos a corrigir.

- [ ] **WebSocket sem throttle** — `pipeline.py:219` chama `_notify_state()` a cada iteração do loop (`time.sleep(0.001)`), potencialmente centenas de vezes/s, e `server.py:40` faz broadcast de cada delta.
  - Correção: limitar envio a ~10–15 Hz (timestamp do último envio) e/ou só emitir quando o estado muda materialmente.
- [ ] **DOM recriado a cada tick** — `index.html:308–339` faz `listContainer.innerHTML = ""` e reconstrói toda a lista de tópicos a cada estado. Isso **impede transições CSS** (a varredura verde não anima, pois o nó é recriado), reseta foco e desperdiça CPU. O `img.src` também é reescrito todo tick (`:275`).
  - Correção: renderizar a lista **uma vez** ao trocar de slide; em updates, apenas alterar `className`/atributos por `id`. Só trocar `img.src` quando o índice muda.
- [ ] **ASR re-transcreve o buffer inteiro** — `_run_asr_step` concatena todo `active_audio` (`pipeline.py:231`) e `asr.transcribe_chunk` reprocessa tudo a cada 0,8 s (`asr.py:39`). Em monólogos longos sem silêncio, custo cresce O(n) e a latência estoura o alvo de < 1,5 s.
  - Correção: aparar áudio já confirmado (janela deslizante) ou forçar segmentação por tempo máximo (ex.: 15–20 s) e reiniciar o estado de stream; manter só a cauda não confirmada.
- [ ] **Medir, não supor** — adicionar harness que loga latência de token confirmado e de atualização de cobertura (ver §13). Sem números, "rápido" é opinião.

---

## 6. Onda P2 — Refinamento do coração semântico

- [ ] **Tempo por tópico (dwell)** — implementar atribuição de tempo falado ao tópico dominante de cada sentença (depende de §3). Habilita: superficial-por-tempo, "tempo gasto por ideia" no relatório e melhor score de aderência.
- [ ] **Confirmação semântica anti-ruído** — já há regra "2 sentenças ≥ τ" (`state.py:126`); documentar e expor como o "LocalAgreement semântico" e cobrir com testes.
- [ ] **Desvio vs. slides adjacentes** — comparar fala também com tópicos dos slides vizinhos para distinguir "adiantou-se/atrasou-se no roteiro" de "divagou de verdade".
- [ ] **Calibração assistida** — modo opcional: rodar sobre um ensaio gravado, sugerir `τ` que minimiza falso-negativo dado um gabarito anotado.
- [ ] **Resampling de áudio** — `FileSource` (`audio.py:85–86`) deve reamostrar (ex.: `soxr`/`librosa`) para 16 kHz em vez de lançar erro; viabiliza validar ASR (turbo × Parakeet) e ensaiar a partir de gravações.

---

## 7. Onda P2 — Reconciliação de design (decisão importante)

O `DESIGN.md` atual é **escuro (Zinc-950, pills, squircles 2rem)**. A nova skill **`minimalist-ui`** é **clara/editorial (warm-monochrome, raios 8–12px, sem `rounded-full` em containers/botões grandes, sem sombras pesadas, sem emojis)**. São direções conflitantes — precisa de decisão consciente, não mistura acidental (que o `aesthetic-usability` aponta como sinal de baixa qualidade).

**Recomendação (equilíbrio):**

- **Tema primário = escuro "instrumento de foco"** (mantém o já construído; melhor para salas de projeção e fadiga ocular em ensaios longos).
- **Adotar `minimalist-ui` como princípios, não como paleta clara imposta:** eliminar emojis, padronizar uma escala de raios consistente, usar tags de status em pastéis dessaturados, `<kbd>` para atalhos, ícones SVG técnicos, whitespace generoso, tipografia editorial.
- **Tema claro editorial = opcional/futuro** para Setup e Relatório (telas "document-style" onde o editorial brilha e não há projeção). Implementar como toggle que respeita preferência do sistema.
- **Atualizar o `DESIGN.md`** para citar explicitamente as 3 novas skills e registrar esta decisão como fonte única da verdade.

> Tarefa-guarda: rodar a skill `aesthetic-usability` como critério de aceite — **consistência** (mesma escala de espaçamento, raios, peso visual) é o maior sinal de qualidade percebida. Hoje há inconsistência (pills 9999px × squircles 2rem × 0.75rem) e muitos `style="..."` inline no HTML.

---

## 8. Onda P2 — UI/UX por skill (tasklist detalhada)

### 8.1 `usability-psychologist` — reduzir custo cognitivo e prevenir erro
- [ ] **Seletor de arquivo nativo** (maior ganho): trocar os inputs de caminho digitado (`index.html:41,46`) por `webview.create_file_dialog` (pywebview). "Reconhecimento > memorização"; elimina erros de digitação de path.
- [ ] **Defaults sensatos**: lembrar a última pasta usada; aceitar arrastar-e-soltar o PDF/roteiro.
- [ ] **Não quebrar o contexto**: transições Setup→HUD→Relatório sem perda de estado; evitar `alert()` (já respeitado — manter).
- [ ] **Consistência de operação**: setas e espaço sempre fazem a mesma coisa; hoje o atalho depende de comparar `style.display === "grid"` (`index.html:496`), frágil — usar variável de estado de view.
- [ ] **Feedback imediato**: ao carregar, mostrar progresso real (modelos baixando/subindo), não só troca de texto do botão (`index.html:448`).

### 8.2 `minimalist-ui` — editorial, sem ruído
- [ ] **Remover todos os emojis/glifos** proibidos: relatório `state.py:252` (✅⚠️❌ → rótulos textuais "Coberto/Superficial/Não abordado" ou SVG); botões `index.html:88–90,290,293` (◀▶⏸ → ícones Phosphor/Radix).
- [ ] **Ícones SVG técnicos** com largura de traço padronizada; play ≠ next (resolve o P0 do glifo duplicado).
- [ ] **`<kbd>` para atalhos** na UI (Setup/HUD): renderizar `←` `→` `espaço` como teclas físicas (borda 1px, mono).
- [ ] **Escala de raios consistente** e tags de status em pastéis dessaturados; sem brilho neon (já alinhado ao DESIGN.md).
- [ ] **Extrair `style=""` inline para classes** (consistência + manutenção).

### 8.3 `aesthetic-usability` — polimento como sinal de confiança
- [ ] **Tokens de espaçamento/raio/tipo** unificados em variáveis CSS; auditar alinhamento ao grid.
- [ ] **Tratar Loading/Empty/Error com o mesmo cuidado** das telas principais (o DESIGN.md §4D já especifica; o código não implementa — ver §10).
- [ ] **Teste de percepção**: validar com alguém que nunca viu a UI (1–2 pessoas) antes de "fechar" o visual.

### 8.4 `high-end-visual-design` — expressividade onde é seguro
- [ ] **Relatório**: já usa Double-Bezel; adicionar reveals escalonados na entrada das seções e um gráfico calmo de tempo/slide (sombra tingida, sem neon). Permitido por ser tela sem fala.
- [ ] **HUD**: manter contido — sem reveals/loops durante a fala (regime de motion do DESIGN.md §6).

### 8.5 `web-design-guidelines` — auditoria final de UI
- [ ] Buscar as guidelines atuais e revisar `index.html`/`index.css`, reportando achados em formato `arquivo:linha`; corrigir foco, contraste, semântica, estados.

---

## 9. Onda P2 — Acessibilidade (checklist mínimo)

Do `usability-psychologist` + Vercel. Hoje quase ausente.

- [ ] **Operável só por teclado** (carregar, iniciar/pausar, navegar, concluir).
- [ ] **Foco visível** em todos os controles — adicionar `:focus-visible` (hoje só inputs têm `:focus`, `index.css:141`); botões-ícone e slider sem anel de foco.
- [ ] **Contraste suficiente** — validar `--text-secondary` (#a1a1aa) sobre superfícies; ajustar onde < 4.5:1.
- [ ] **Regiões ARIA ao vivo** — transcrição (`index.html:103`) como `role="status"` `aria-live="polite"`; banner de desvio (`:99`) como `role="alert"`.
- [ ] **Rótulos e erros de formulário** descritivos (já há `aria-label` nos botões; manter e revisar).
- [ ] **`alt` significativo** na imagem do slide (não "Carregando slide…" permanente).
- [ ] **Slider** com `aria-valuetext` legível (ex.: "Sensibilidade 0,62").

---

## 10. Onda P2 — Estados de Loading / Empty / Error

Especificados no `DESIGN.md §4D`, **ausentes** no código.

- [ ] **Loading**: skeleton com a forma do HUD enquanto modelos sobem (sem spinner). Hoje só muda o texto do botão (`index.html:448`).
- [ ] **Empty**: tela de Setup como composição guiada (ilustração de linha fina + instrução "carregue PDF e roteiro"), não um formulário plano.
- [ ] **Error**: mensagens inline acionáveis para mic ausente, CUDA indisponível, PDF inválido, roteiro vazio (o `parse_roteiro` já pode levantar `ValueError` em `pipeline.py:51`, mas a UI não distingue causa).

---

## 11. Onda P3 — Relatório e evolução

- [ ] **Sem emojis** (ver §8.2) e observações no padrão **problema + evidência + recomendação** (parcialmente já em `state.py:257–261`; padronizar e incluir similaridade + tempo como evidência).
- [ ] **Tempo-alvo por slide** — exibir tempo gasto **vs. alvo** e sinalizar slides longos/curtos (depende do roteiro estendido, §12).
- [ ] **Gráfico de distribuição de tempo** por slide (Chart.js inline ou SVG), calmo e sem dados inventados (DESIGN.md anti-padrão §7.7).
- [ ] **Abrir/exportar relatório** — botão para abrir o `.md`/`.html` salvo; hoje salva em `runs/` (`server.py:288`) sem o usuário saber onde.
- [ ] **Evolução** — já calculada (`server.py:75–132`); após corrigir o P0 do `Optional`, exibir tendência em mini-gráfico e texto (delta de cobertura, tempo, desvios).

---

## 12. Onda P3 — Roteiro e entrada estendidos

- [ ] **Tempo-alvo por slide** no `roteiro.md` — sintaxe opcional no cabeçalho (ex.: `## Slide 3 (90s)`), parseada em `parser.py`. Habilita análise de tempo vs. alvo.
- [ ] **Validação de roteiro** — avisar tópicos vazios, slides sem tópicos, duplicatas de índice.
- [ ] **Resampling de áudio** (ver §6) para aceitar gravações 44.1/48 kHz.
- [ ] **Projeto-exemplo** versionado (`examples/`): um `roteiro.md` real + um PDF curto, para "abrir e usar" em 30 s (apoia onboarding por exemplo).

---

## 13. Onda P3 — Testes e qualidade

Hoje: testes para matcher, parser, pipeline, state. Faltam camadas críticas.

- [ ] **`asr.py`** — testar LocalAgreement-2 (confirmação de prefixo estável, `force_confirm_all`) com sequências sintéticas.
- [ ] **`audio.py`** — testar resampling e `FileSource` (pós-§6).
- [ ] **Integração e2e** — `FileSource` com áudio de transcrição conhecida → asseverar cobertura/tempos/desvios esperados (gabarito).
- [ ] **Latência** — harness que mede token confirmado (< 1,5 s) e atualização de cobertura (< 200 ms) e falha se exceder.
- [ ] **Servidor** — testar handlers (`load_project`, `toggle_play`, `get_report`) com WS mock.
- [ ] **Acurácia de cobertura** — sobre 3 ensaios anotados à mão, exigir falso-negativo < 10% (critério do plano original).
- [ ] **Runner único** — `pytest` + script de qualidade (lint + tipos) rodável com um comando.

---

## 14. Onda P4 — Empacotamento e "abrir e usar"

> A diretriz do produto é "abrir, carregar, treinar". Falta a casca de distribuição.

- [ ] **`requirements.txt` pinado** (faster-whisper, sentence-transformers, silero-vad, sounddevice, soundfile, pymupdf, pywebview, websockets, torch + índice CUDA). Hoje **não existe**.
- [ ] **`config.py` / `config.toml`** central (§3): modelos, device, DPI, limiares, cadências, porta WS — em vez de valores hardcoded espalhados.
- [ ] **Persistir calibração e preferências** (último `τ`, última pasta, tema) em `~/.tcc-trainer/` ou `config` local.
- [ ] **README** com pré-requisitos (GPU/CUDA), instalação, formato do `roteiro.md`, atalhos e solução de problemas.
- [ ] **Pré-download de modelos** com progresso (primeira execução baixa Whisper + e5; hoje sem feedback).
- [ ] **Launcher único** (`run.py`/`.bat`) e, depois, empacotar com PyInstaller para um executável "clique e abra".
- [ ] **Porta WS configurável** e checagem de porta ocupada (`server.py:325` fixa 8765).

---

## 15. Onda P5 — Observabilidade e detalhes finais

- [ ] **Logging estruturado** (substituir `print` por `logging` com níveis e arquivo em `runs/logs/`).
- [ ] **Overlay de dev** opcional com latências ao vivo (token, cobertura, FPS de update) para regressões de performance.
- [ ] **Tratamento de reconexão WS** já existe (`index.html:209–214`); adicionar backoff e estado "reconectando" mais explícito.
- [ ] **Limpeza**: remover `__pycache__` do versionamento (`.gitignore`), `verify_cuda.py` vira `scripts/`.

---

## 16. Roadmap priorizado (ondas)

| Onda | Foco | Itens-chave | Resultado |
|---|---|---|---|
| **P0** | Não quebrar | §2 (5 bugs) | App roda de forma confiável, layout do relatório íntegro. |
| **P1** | Correto + fluido | §3, §4, §5 | Núcleo logicamente correto; tempo real sem flood/jank; latência medível. |
| **P2** | Núcleo + design + a11y | §6, §7, §8, §9, §10 | Coração refinado; design reconciliado e consistente; acessível; estados completos. |
| **P3** | Útil de verdade | §11, §12, §13 | Relatório acionável com tempo-alvo e gráficos; roteiro estendido; testes sólidos. |
| **P4** | Abrir e usar | §14 | Instalação reproduzível, config central, README, exemplo, launcher. |
| **P5** | Polimento | §15 | Observabilidade, logs, limpeza final. |

Sequência recomendada: **P0 → P1** numa primeira leva (correção e fluidez), **P2** na segunda (qualidade percebida e núcleo), **P3–P4** na terceira (completude e distribuição), **P5** contínuo.

---

## 17. Definição de "impecável" (critérios de aceite)

- **Correção:** zero bugs P0/P1; `import src.server` sem erro; relatório com DOM válido.
- **Latência (medida):** token confirmado < 1,5 s; atualização de cobertura < 200 ms; sem crescimento de latência em monólogo de 3 min.
- **Núcleo:** falso-negativo de cobertura < 10% em 3 ensaios anotados; desvio sem falso-positivo em fala on-topic sobre tópico já coberto.
- **Tempo real:** WebSocket ≤ 15 Hz; tópicos transicionam com animação (DOM preservado); VRAM < 4 GB estável após múltiplos ensaios.
- **Design/UX:** zero emojis; seletor de arquivo nativo; foco visível e operação 100% por teclado; estados loading/empty/error implementados; consistência visual (escala única de espaçamento/raio).
- **Completude:** `requirements.txt` + README + `config` + projeto-exemplo; abrir → treinar em < 60 s (com modelos já baixados).

---

## 18. Auditoria de remoção (evitar over-engineering)

Para manter a filosofia minimalista, **não** fazer agora:

- LLM no caminho crítico (continua fora; no máximo no relatório, opcional).
- Parsing nativo de `.pptx` (PDF resolve).
- Tema claro editorial completo antes do P4 (princípios sim, repintura total não).
- Multiusuário, nuvem, auth, telemetria — fora de escopo permanente.
- Diarização, prosódia, detecção de vícios de linguagem — só se sobrar tempo (Opcional).

Pergunta-guia: *se eu tivesse só dois dias, faria P0+P1.* É o núcleo de "correto e fluido". O resto é elevação.

---

## 19. Apêndice — Inventário de bugs com evidência

| # | Severidade | Evidência | Problema | Correção |
|---|---|---|---|---|
| 1 | **P0** | `server.py:75` | `Optional` usado sem import → `NameError` no import | Importar `Optional` |
| 2 | **P0** | `index.html:149,162–167` (div 50/49) | `</div>` faltando quebra layout do relatório | Fechar `report-summary-cards` |
| 3 | **P0** | `index.html:89,90` | Play e Next = mesmo glifo `▶` | Ícones SVG distintos |
| 4 | **P0** | `server.py:215`; `state.py:113–114` | `calibrate` no-op; limiares hardcoded | Ligar slider à config |
| 5 | **P0** | `server.py:166`; `index.html:473` | Vazamento de pipeline/VRAM ao recarregar | Liberar modelo + cache |
| 6 | **P1** | `pipeline.py:144–165` | Desvio falso-positivo (só compara não cobertos) | Comparar todos os tópicos |
| 7 | **P1** | `pipeline.py:133–135` | Desvio ignorado após cobertura total | Separar desvio do matching |
| 8 | **P1** | `state.py:22,74–77` | `duration_spoken` nunca somado | Atribuir tempo ao tópico |
| 9 | **P1** | `pipeline.py:22` | Segmentação só por pontuação | Fallback por tempo/palavras |
| 10 | **P1** | `pipeline.py:219`; `server.py:40` | `_notify_state` sem throttle (flood WS) | Limitar a ~10–15 Hz |
| 11 | **P1** | `index.html:308–339` | Lista recriada por tick (sem transição, reset de foco) | Render 1×, atualizar por id |
| 12 | **P1** | `asr.py:39`; `pipeline.py:231` | Re-transcrição do buffer inteiro (latência O(n)) | Janela/aparo de áudio |
| 13 | **P1** | `audio.py:30` | Erro de mic não chega à UI | try/except + `error` |
| 14 | **P2** | `state.py:252` | Emojis no relatório (proibidos no DESIGN.md) | Rótulos/SVG |
| 15 | **P2** | `index.html:41,46` | Caminho de arquivo digitado à mão | File dialog nativo |
| 16 | **P2** | `index.css:141`; sem `:focus-visible` | Acessibilidade de foco ausente | Anéis de foco + ARIA |
| 17 | **P2** | `audio.py:85–86` | `FileSource` exige 16 kHz exato | Resampling |
| 18 | **P3** | `parser.py` | Sem tempo-alvo por slide | Estender sintaxe |
| 19 | **P4** | raiz | Sem `requirements.txt`/README/config/exemplo | Empacotar |

---

### Skills aplicadas neste plano
`minimalist-ui` (§7, §8.2), `usability-psychologist` (§8.1, §9), `aesthetic-usability` (§7, §8.3, §10), `high-end-visual-design` (§8.4, §11), `web-design-guidelines` (§8.5, §9), `taste-design` (§7 — atualizar `DESIGN.md`), `redesign-existing-projects` (§8 como método de auditoria→diagnóstico→correção sem reescrever do zero).

> **Regra de ouro:** corrigir antes de enfeitar; refinar o núcleo antes do pixel; e toda escolha visual serve à não-distração durante o ensaio.
