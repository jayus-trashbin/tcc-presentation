# Implementation Plan — Treinador Local de Apresentações de TCC

> **Tese central deste plano:** o coração do produto **não** é a transcrição nem a exibição de slides. É um **motor de comparação semântica incremental em tempo real** que responde, continuamente, a uma única pergunta:
>
> *"O que eu planejei dizer neste slide?"* **vs.** *"O que eu efetivamente comuniquei até agora?"*
>
> Se esse motor for excelente, o produto é um treinador. Se for ruim, vira um visualizador de slides com legenda. **Toda decisão arquitetural abaixo serve a esse núcleo.**

**Contexto de execução assumido:** uso local e individual, Windows + GPU NVIDIA dedicada, desenvolvedor confortável com código, PT-BR. Sem nuvem, sem autenticação, sem multiusuário.

---

## 1. Análise do problema

### 1.1 Objetivos

**Objetivo principal:** medir, em tempo real, o **alinhamento entre as ideias planejadas e as ideias efetivamente comunicadas**, e converter isso em feedback acionável que torne cada ensaio melhor que o anterior.

**Objetivos secundários:** consciência de tempo (por slide e total), percepção imediata do que falta cobrir, e evidência objetiva da evolução entre ensaios.

**Explicitamente fora de escopo (decisão de produto):** avaliar memorização literal, ser teleprompter, ser editor de slides, gerenciar múltiplos usuários.

### 1.2 Métricas de sucesso do produto

| Métrica | Alvo | Por quê |
|---|---|---|
| Latência de transcrição confirmada | < 1,5 s | Abaixo disso, o feedback "acompanha" a fala. |
| Latência de atualização de cobertura | < 200 ms após sentença confirmada | A marcação de tópico precisa parecer instantânea. |
| Tempo até o primeiro uso (abrir → ensaiar) | < 60 s | Zero atrito é requisito, não luxo. |
| Precisão da detecção de cobertura | falso-negativo < 10% após calibração | Marcar "esquecido" o que foi dito destrói a confiança. |
| VRAM total | < 4 GB | Cabe em qualquer GPU dedicada moderna. |

### 1.3 Fontes de atrito, distração e gargalos cognitivos

- **Atrito de entrada:** parsing de `.pptx`, formatos de roteiro complexos, configuração de áudio. → Mitigar com PDF + roteiro em Markdown simples.
- **Distração durante o ensaio:** excesso de números na tela tira o apresentador do estado de fluxo. → Mostrar **pouco e categórico** (verde/amarelo/vermelho), não dashboards.
- **Gargalo cognitivo:** o apresentador não consegue, ao mesmo tempo, falar e ler texto denso. → O painel de roteiro mostra **tópicos curtos que mudam de estado**, não parágrafos para ler.

---

## 2. Classificação de funcionalidades

Critério: cada funcionalidade precisa justificar sua existência.

| Funcionalidade | Classe | Observação |
|---|---|---|
| Carregar slides (PDF) + roteiro (Markdown) | **Essencial** | Entrada mínima do sistema. |
| Slide atual em foco | **Essencial** | Âncora visual. |
| Transcrição local em tempo real, baixa latência | **Essencial** | Insumo do núcleo. |
| **Comparação semântica incremental (cobertura de tópicos)** | **Essencial** | **O coração.** |
| Tópicos cobertos vs. não cobertos (ao vivo) | **Essencial** | Saída direta do núcleo. |
| Tempo no slide + tempo total | **Essencial** | Barato e de alto valor. |
| Relatório final: cobertura, esquecidos, tempo/slide, duração | **Essencial** | Razão de ser do "treinador". |
| Nível de aderência ao vivo (score agregado) | Importante | Derivado da cobertura. |
| Tópicos abordados superficialmente | Importante | Exige limiar de "profundidade". |
| Detecção de desvio de assunto | Importante | Embedding com baixa similaridade a todos os tópicos. |
| Evolução vs. ensaios anteriores | Importante | Logs locais em JSON. |
| Múltiplas variações de frase por tópico | Importante | Aumenta robustez do matching. |
| LLM local para redigir insights do relatório | Opcional | Fora do caminho crítico (só no relatório). |
| Ritmo (palavras/min), vícios de linguagem ("é...", "tipo") | Opcional | Útil, não central. |
| Slider de sensibilidade / calibração | Opcional | Ajuda a afinar limiares. |
| Memorização literal / match palavra-a-palavra | **Dispensável** | Contraria o objetivo declarado. |
| Multiusuário, login, sync, nuvem, hosting | **Dispensável** | Remover por completo. |
| Onboarding, wizard de configuração | **Dispensável** | Abrir e usar. |
| Parsing nativo de `.pptx`, edição de slides | **Dispensável** (no MVP) | PDF resolve com 1% do esforço. |

---

## 3. O núcleo — motor de comparação semântica incremental

Esta é a seção mais importante do documento. Tudo aqui é projetado para **processamento contínuo e incremental**, nunca recomputando o que já foi resolvido.

### 3.1 Modelo de dados

**Roteiro** = lista de slides; cada slide tem uma lista de **tópicos**; cada tópico tem 1..n **variações de frase** (formas diferentes de dizer a mesma ideia) e um **peso** opcional (importância).

Formato de autoria mínimo e humano-editável (`roteiro.md`):

```markdown
## Slide 3
- Definição do problema | Qual gap motivou o trabalho | O problema que ninguém resolveu ainda
- Justificativa da relevância
- !Objetivo geral        # "!" marca tópico de peso alto (não pode faltar)

## Slide 4
- Método escolhido | Abordagem metodológica
- Limitações do método
```

Cada linha vira um tópico; o caractere `|` separa variações; `!` marca importância alta. Isso elimina qualquer GUI de configuração no MVP.

**Pré-computação (uma vez, ao carregar):** embedding de cada variação de cada tópico → vetor por tópico `e(T_i)` (média L2-normalizada das variações, ou guardar todas as variações e usar o máximo na comparação). Custo único, fora do caminho crítico.

### 3.2 Pipeline em tempo real

```
Microfone (16 kHz mono, frames de 32 ms)
        │
        ▼
[Silero VAD]  ── detecta fala vs. silêncio (RTF ~0,004) ──► descarta silêncio
        │ (segmentos com voz)
        ▼
[ASR streaming]  faster-whisper large-v3-turbo (GPU)
        │         política LocalAgreement-2 → confirma prefixo estável
        ▼
[Buffer de transcrição]  acumula texto CONFIRMADO do slide atual
        │  (dispara a cada sentença/cláusula confirmada OU a cada ~1 s)
        ▼
[Matcher semântico]  embed APENAS das sentenças novas
        │            cosseno vs. tópicos AINDA NÃO cobertos do slide
        ▼
[Estado de cobertura]  cobertos / não cobertos / superficiais / desvios
        │
        ▼
[UI via WebSocket]  atualização reativa (verde/amarelo/vermelho + timers)
```

### 3.3 Algoritmo de cobertura (o "LocalAgreement semântico")

A ideia que torna o ASR estável (LocalAgreement: confirmar só o que se repete) é reaplicada à semântica, para evitar marcar tópicos com base em ruído transitório.

Para cada sentença confirmada `s` (já embeddada como `e(s)`):

1. Para cada tópico **não coberto** `T_i` do slide atual, calcular `sim = cos(e(s), e(T_i))` (usando o **máximo** entre as variações do tópico).
2. Manter, por tópico, o **máximo acumulado** de similaridade e quantas sentenças distintas o atingiram.
3. **Marcar como coberto** quando:
   - `sim ≥ τ_alta` em **uma** sentença (sinal forte), **ou**
   - `sim ≥ τ` em **duas** sentenças distintas (confirmação por concordância — análogo ao LocalAgreement-2).
4. **Aderência ao vivo** = soma ponderada (pelos pesos dos tópicos) de tópicos cobertos / total ponderado do slide. É isso que vira o medidor verde/amarelo/vermelho.

**Eficiência incremental (regra de ouro):**

- Nunca re-embeddar texto já confirmado (cada sentença é embeddada **uma vez**).
- Comparar apenas contra o conjunto de tópicos **não cobertos** (conjunto que só encolhe).
- Embeddings de tópicos são cacheados na carga.
- Custo por atualização ≈ 1 embedding + *k* produtos escalares ≪ 30 ms. Sobra folga enorme em GPU.

### 3.4 Detecção de desvio e de superficialidade

**Desvio de assunto:** uma sentença cuja **máxima** similaridade contra **todos** os tópicos do slide atual (e dos slides adjacentes) fica abaixo de `τ_baixa` é candidata a divagação. Acumula-se a fração de tempo/sentenças em desvio.

**Cobertura superficial:** tópico marcado como coberto, mas com **evidência fraca** — melhor similaridade na faixa `[τ, τ+0,05]` **ou** tempo de fala mapeado ao tópico abaixo de um mínimo (ex.: < 8 s). Sinaliza "tocou no assunto, mas de leve".

Ambos são **observações com evidência** (valor de similaridade, timestamp, trecho), nunca rótulos vagos.

### 3.5 Calibração (honestidade de engenharia)

Os limiares dependem do modelo de embedding e do estilo de fala. Não existe número universal. Valores **iniciais sugeridos** para `multilingual-e5-small` (que usa prefixos `query:`/`passage:`), a refinar com 2–3 ensaios reais:

| Parâmetro | Valor inicial | Função |
|---|---|---|
| `τ` (cobertura) | 0,62 | Limiar base de "ideia mencionada". |
| `τ_alta` (cobertura forte) | 0,72 | Confirma com uma só sentença. |
| `τ_baixa` (desvio) | 0,40 | Abaixo disso, provável divagação. |
| Mínimo de fala/tópico (superficial) | 8 s | Abaixo disso, cobertura rasa. |

Expor um **slider de sensibilidade** (Opcional) que desloca `τ` globalmente resolve 90% do ajuste fino sem UI complexa.

---

## 4. Stack tecnológica — decisão

Princípio: **uma só linguagem no caminho crítico, GPU nativa, mínimo de peças móveis.** O ecossistema de IA em tempo real (Whisper, VAD, embeddings) é Python-first; forçar outra linguagem só adiciona pontes frágeis.

**Decisão:**

- **Backend / núcleo:** **Python** (asyncio), processo único. Bibliotecas: `faster-whisper` (ASR), `silero-vad`, `sentence-transformers` (embeddings), `sounddevice` (áudio), `PyMuPDF` (renderizar páginas do PDF).
- **UI:** **uma única página HTML/CSS/JS** renderizada em janela nativa via **`pywebview`** (sem toolchain Node, sem Electron). Comunicação backend↔UI por **WebSocket local** (`uvicorn`/`websockets`).
- **Entrada de slides:** **PDF** (exportado de qualquer ferramenta). **Roteiro:** `roteiro.md` (seção 3.1).
- **Persistência:** arquivos **JSON** locais por ensaio (seção 7). Sem banco de dados.

Por que não Tauri/Electron: agregam Rust/Node e empacotamento só para desenhar um retângulo com um slide e uma barra lateral. `pywebview` entrega a mesma sensação de "app nativo de tarefa única" com uma dependência e zero build de frontend.

### 4.1 Comparação de modelos (a melhor IA é a que não é percebida)

**Reconhecimento de fala (ASR):**

| Modelo | Latência / velocidade | PT-BR | Memória | Veredito |
|---|---|---|---|---|
| **faster-whisper `large-v3-turbo`** | ~216× tempo real; sub-1 s/chunk em GPU; decoder de 32→4 camadas (+0,3% WER) | Forte (idioma de alto recurso) | ~1,5–2 GB VRAM (int8_float16) | **Padrão recomendado.** Maturidade + qualidade pt-BR. |
| NVIDIA **Parakeet-TDT 0.6b v3** | Streaming nativo, latência ainda menor, modelo minúsculo (0,6B) | Suporta PT, **mas treinado em PT europeu** — validar em pt-BR | < 2 GB VRAM | **Alternativa de menor latência.** Trocar e medir WER na sua voz. |
| `whisper large-v3` (cheio) | ~6,5× tempo real (RTX 5090) | Excelente | ~3–4 GB VRAM | **Fallback de qualidade** se turbo errar muito em pt-BR. |
| Vosk / modelos pequenos | Baixíssimo custo | pt-BR limitado | Mínima | Qualidade insuficiente para o objetivo. |

> **Recomendação de arquitetura:** colocar o ASR atrás de uma **interface plugável** (`transcribe_stream()`), começar com `large-v3-turbo` e medir, na sua própria voz, WER e latência contra `Parakeet-TDT v3`. Escolher por **evidência**, não por reputação.

**Streaming sobre o Whisper:** política **LocalAgreement-2** (de `whisper_streaming`/WhisperLiveKit) para confirmar prefixos estáveis; `MinChunkSize` ~0,5–1,0 s controla o trade-off latência×qualidade (latência computacional média reportada ~3,3 s no pior caso, mas cai bastante com chunk curto + turbo + GPU).

**VAD:** **Silero VAD** — RTF ~0,004, frames de 32 ms, ponta-a-ponta com ASR na casa de 380–520 ms. Custo desprezível e evita rodar o ASR no silêncio.

**Embeddings (núcleo semântico):**

| Modelo | Latência | PT-BR | Veredito |
|---|---|---|---|
| **`multilingual-e5-small`** | ~10 ms/sentença | Bom (multilíngue) | **Padrão recomendado** — rápido e suficiente. |
| **EmbeddingGemma-300M** (Google, 2025) | < 22 ms (até em EdgeTPU); < 200 MB quantizado | Forte multilíngue on-device | Alternativa moderna se quiser mais qualidade. |
| BGE-M3 | < 30 ms | 100+ idiomas | Mais qualidade, leve custo extra. |

Em GPU, qualquer um destes torna o custo de embedding **imperceptível** (< 30 ms), confirmando que a comparação semântica pode rodar a cada sentença sem comprometer a latência.

---

## 5. Análise de tempo real

| Estágio | Frequência | Latência máx. aceitável | Estratégia incremental |
|---|---|---|---|
| Captura de áudio | frames de 32 ms | — | Buffer circular. |
| VAD (Silero) | por frame (32 ms) | poucos ms | Descarta silêncio antes do ASR. |
| ASR (confirmação) | `MinChunkSize` 0,5–1,0 s | **< 1,5 s** token confirmado | LocalAgreement-2; nunca reprocessa áudio confirmado. |
| Matcher semântico | por sentença confirmada (~1 s) | **< 200 ms** | Embedda só o novo; compara só tópicos abertos. |
| Timers / UI | 10 Hz (100 ms) | — | Tick leve; estado empurrado por WebSocket. |

**Regras anti-recomputação:** áudio confirmado nunca volta ao ASR; texto confirmado é embeddado uma única vez; tópicos cobertos saem do conjunto de comparação; embeddings de referência são cacheados na carga.

---

## 6. As três soluções

### 6.1 Solução Ideal (sem restrições técnicas)

ASR com alinhamento por palavra + confiança; **cross-encoder** ajustado ao domínio para julgar *entailment* (a ideia X foi realmente comunicada?) com justificativa; **LLM local** como juiz semântico em tempo real; análise prosódica (ritmo, pausas, vícios); analytics longitudinal rico. **Melhor feedback possível**, porém mais peças móveis, mais latência e mais manutenção — o juiz LLM no caminho crítico ameaça o requisito de < 200 ms.

### 6.2 Solução Recomendada (melhor equilíbrio) ✅

- **Caminho crítico 100% determinístico e barato:** `faster-whisper large-v3-turbo` (GPU) + LocalAgreement-2 + Silero VAD → cobertura por **bi-encoder** (`e5-small`) com limiares calibrados + detecção leve de desvio/superficialidade.
- **LLM local opcional fora do caminho crítico:** usado **apenas no relatório final** para redigir observações acionáveis e enriquecer a análise de desvios — nunca durante a fala.
- **Backend Python de processo único + UI `pywebview` + WebSocket.** Slides em PDF, roteiro em Markdown, logs em JSON.

**Por que esta é a escolha:** mantém o coração (comparação semântica) **rápido, previsível e calibrável**, isola a parte cara (LLM) onde a latência não importa, usa **uma linguagem**, roda nativo em GPU e cabe num MVP de ~2 semanas. Maximiza valor por unidade de complexidade.

### 6.3 Solução Minimalista (menor implementação com valor real)

`faster-whisper large-v3-turbo` via wrapper de streaming pronto (WhisperLiveKit) → roteiro `.md` (1 tópico por linha) → cobertura por cosseno ≥ `τ` com `e5-small` → UI de página única (imagem do slide + checklist que fica verde + dois timers) → relatório final em Markdown (cobertura %, tópicos esquecidos, tempo/slide). Sem LLM, sem score de desvio, sem superficialidade. **Já entrega o núcleo:** "o que planejei dizer × o que de fato disse."

> **Estratégia de construção:** a Minimalista **é o MVP** e contém o coração. Construa-a primeiro; só então adicione, da Recomendada, desvio/superficialidade, evolução e o LLM do relatório. A Ideal fica como visão de longo prazo.

---

## 7. Modelo de feedback

Princípio: todo feedback é **objetivo, mensurável e acionável**. Cada observação declara **problema + evidência + recomendação**. Nada de "foi bom" ou "ficou confuso".

### 7.1 Ao vivo (mínimo, não-distrativo)

- Medidor de aderência do slide: **verde / amarelo / vermelho**.
- Checklist de tópicos do slide mudando de estado (aberto → coberto; aviso de superficial).
- Timer do slide e timer total.
- Flash discreto de "desvio" quando a fala sai do assunto por tempo prolongado.

### 7.2 Relatório final (objetivo e acionável)

Gerado ao encerrar, salvo em Markdown/HTML. Estrutura:

- **Cobertura:** % por slide e global; lista de **tópicos esquecidos** com a frase-referência exata.
- **Superficiais:** tópicos cobertos com evidência fraca (mostra similaridade e tempo de fala).
- **Desvios:** trechos sinalizados com timestamp e excerto da transcrição.
- **Tempo:** distribuição por slide vs. alvo; duração total vs. alvo; slides longos/curtos demais.
- **Evolução:** deltas vs. ensaios anteriores (cobertura, tempo, desvios).

Exemplo de observação no padrão exigido:

> **Slide 4 — tópico "Limitações do método": não detectado.** *Evidência:* similaridade máxima 0,41 < 0,62; nenhuma sentença próxima do conceito. *Recomendação:* inclua uma frase explícita sobre as limitações (ex.: tamanho da amostra) antes de avançar.

### 7.3 Evolução entre ensaios

Cada ensaio salva um JSON em `runs/AAAA-MM-DD_HHMM.json` com: cobertura por slide, tempos, desvios, transcrição. Um índice agregado calcula tendências (cobertura média subindo? tempo convergindo para o alvo? menos desvios?). Sem banco de dados — arquivos locais bastam.

---

## 8. Arquitetura de software

```
┌─────────────────────────── Processo Python (asyncio) ───────────────────────────┐
│                                                                                  │
│  AudioThread ──► VAD ──► ASRWorker(GPU) ──► TranscriptBuffer ──► SemanticMatcher  │
│   (sounddevice)         (faster-whisper)    (LocalAgreement)     (e5-small + cos) │
│                                                   │                     │         │
│                                                   ▼                     ▼         │
│                                            StateStore (cobertura, tempos, desvios)│
│                                                   │                               │
│                                                   ▼                               │
│                                         WebSocket Server (uvicorn)                │
└───────────────────────────────────────────────────┬─────────────────────────────┘
                                                     │ (JSON de estado, ~10 Hz)
                                                     ▼
                                   pywebview  →  UI de página única
                              [ slide (PyMuPDF) | trilha de tópicos | timers | medidor ]
```

- **Isolamento de processamento:** o ASR roda em worker dedicado (thread/processo) para não bloquear o loop assíncrono nem a UI.
- **IPC:** WebSocket local empurra apenas o **delta de estado**, não a transcrição inteira a cada tick.
- **UI:** sem framework pesado; HTML + JS puro (ou Preact via CDN se quiser componentes). Atalhos: setas trocam slide, espaço inicia/pausa.

---

## 9. Roadmap de ~2 semanas

> *"Se eu tivesse só duas semanas, o que realmente importaria?"* — Resposta: o núcleo de comparação semântica funcionando ponta-a-ponta. O resto é incremento.

**Semana 1 — provar o coração**

1. Esqueleto Python + janela `pywebview` + carregar PDF (PyMuPDF) e navegar slides. *(0,5 dia)*
2. Parser do `roteiro.md` → tópicos + variações + pesos; pré-computar embeddings (`e5-small`). *(0,5 dia)*
3. Captura de áudio + Silero VAD + `faster-whisper large-v3-turbo` em GPU, imprimindo transcrição confirmada (LocalAgreement-2). *(1,5 dia)*
4. **SemanticMatcher incremental** + StateStore + checklist ao vivo que fica verde. *(1,5 dia)* ← **marco crítico: o núcleo está vivo.**
5. Timers (slide/total) + medidor de aderência. *(0,5 dia)*

**Semana 2 — transformar em treinador**

6. Relatório final (cobertura, esquecidos, tempo/slide, duração) em Markdown/HTML. *(1 dia)*
7. Detecção de desvio + cobertura superficial com evidências. *(1 dia)*
8. Logs JSON por ensaio + métricas de evolução. *(1 dia)*
9. **Calibração** de limiares com ensaios reais + slider de sensibilidade. *(1 dia)*
10. Polimento de UX (atalhos, estados vazios, foco visual) + opcional: LLM local no relatório. *(1 dia)*

---

## 10. Métricas de sucesso e validação

- **Latência:** medir latência de token confirmado (alvo < 1,5 s) e de atualização de cobertura (< 200 ms) com logs de timestamp.
- **Qualidade da cobertura:** rodar 3 ensaios, anotar manualmente quais tópicos foram ditos, comparar com a detecção automática → ajustar `τ` até falso-negativo < 10%.
- **ASR:** medir WER aproximado em pt-BR (turbo vs. Parakeet) num trecho transcrito à mão; escolher o backend por evidência.
- **Recurso:** confirmar VRAM < 4 GB e ausência de travadas na UI durante fala contínua de 10+ min.

---

## 11. Auditoria final — o que foi removido

- **Match palavra-a-palavra / memorização:** removido (contraria o objetivo).
- **`.pptx` nativo, edição de slides:** removido do MVP (PDF cobre com fração do esforço).
- **Electron/Tauri, Node, banco de dados, servidor:** removidos (`pywebview` + JSON bastam).
- **LLM no caminho crítico:** removido do tempo real (só no relatório, se houver).
- **Dashboards densos ao vivo:** removidos (verde/amarelo/vermelho + checklist).

O que sobra é o **núcleo**: carregar PDF + roteiro, transcrever localmente com baixa latência, comparar semanticamente de forma incremental e devolver feedback objetivo.

---

## 12. Riscos e mitigações

| Risco | Mitigação |
|---|---|
| Limiares semânticos mal calibrados (falsos positivos/negativos) | Calibração com 2–3 ensaios reais + confirmação por 2 sentenças + slider de sensibilidade. |
| `large-v3-turbo` com WER ruim em pt-BR | ASR plugável; fallback para `large-v3` cheio ou teste de Parakeet-TDT v3. |
| Latência de streaming alta em fala rápida | `MinChunkSize` curto + turbo + GPU; VAD evita processar silêncio. |
| Roteiro mal estruturado degrada matching | Formato `.md` simples + variações por tópico aumentam robustez. |
| Distração pelo excesso de feedback ao vivo | Manter UI categórica e mínima; detalhe fica no relatório final. |

---

## 13. Parâmetros padrão sugeridos (ponto de partida)

```text
Áudio:        16 kHz mono, frames de 32 ms
VAD:          Silero, prob. de fala ≥ 0,5
ASR:          faster-whisper large-v3-turbo, compute_type=int8_float16,
              beam_size=1–5, MinChunkSize=0,5–1,0 s, LocalAgreement-2
Embeddings:   multilingual-e5-small (prefixos query:/passage:), vetores L2-normalizados
Cobertura:    τ=0,62 ; τ_alta=0,72 ; τ_baixa=0,40 ; mín. fala/tópico=8 s
UI:           tick 10 Hz, estado via WebSocket
Persistência: runs/AAAA-MM-DD_HHMM.json + índice de evolução
```

---

## Fontes

- [faster-whisper (SYSTRAN)](https://github.com/SYSTRAN/faster-whisper) · [Deployment/latency guide](https://www.spheron.network/blog/faster-whisper-gpu-cloud-production-deployment-guide/) · [Whisper v3 Turbo em tempo real](https://simplismart.ai/blog/fastest-whisper-v3-turbo-serving-millions-of-requests-at-1300-real-time-with-simplismart)
- [whisper_streaming (LocalAgreement)](https://github.com/ufal/whisper_streaming) · [Turning Whisper into a Real-Time System (arXiv)](https://arxiv.org/abs/2307.14743) · [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit)
- [whisper-large-v3-turbo (Hugging Face)](https://huggingface.co/openai/whisper-large-v3-turbo) · [Melhores STT open source 2026 (Northflank)](https://northflank.com/blog/best-open-source-speech-to-text-stt-model-in-2026-benchmarks)
- [NVIDIA Parakeet-TDT 0.6b v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) · [Canary-1b-v2](https://huggingface.co/nvidia/canary-1b-v2) · [NVIDIA multilingual speech models](https://blogs.nvidia.com/blog/speech-ai-dataset-models/)
- [Silero VAD em tempo real](https://rajatpandit.com/agentic-ai/real-time-audio-vad/) · [Guia VAD 2026 (Picovoice)](https://picovoice.ai/blog/complete-guide-voice-activity-detection-vad/)
- [Modelos de embedding open source 2026 (BentoML)](https://www.bentoml.com/blog/a-guide-to-open-source-embedding-models) · [Comparação de latência E5/BGE/MiniLM](https://aimultiple.com/open-source-embedding-models) · [EmbeddingGemma / multilíngue](https://zeroentropy.dev/articles/best-multilingual-embedding/)
