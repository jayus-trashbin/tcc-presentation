# Especificação de Ingestão do Roteiro Real

> Como o treinador deve **ler o formato que o Kawê realmente usa** (ex.: `ROTEIR_1.MD`) e convertê-lo no modelo semântico do núcleo. Decisões do usuário: **juntar as 3 versões** (qualquer estilo conta como cobertura) e **as 3 servem para pontuar**.

**Por que este documento existe:** o `parser.py` atual (`## Slide N` + bullets `-`) é **incompatível** com o roteiro real (prosa, 3 versões, metas de tempo embutidas, slides agrupados). Forçar o usuário a converter o roteiro viola a diretriz "abrir, carregar, treinar". Logo, **o parser deve se adaptar ao formato do usuário** — esta é a especificação dessa adaptação.

---

## 1. Anatomia do arquivo real

Um único `.md` contém, nesta ordem:

1. **Front-matter** (ignorar no parsing de fala): título, autor/orientador, descrição das 3 versões, "Como estudar", tabela **"Números que você não pode errar"**, tabela **"Cronometragem"**.
2. **Três blocos de versão**, cada um iniciado por `# VERSÃO N — <Tom>`:
   - V1 — Formal de banca · V2 — Didático e fluido · V3 — Direto e enxuto.
   - Mesmo conteúdo e **mesma sequência de slides**; muda só o tom.
3. **Apêndice** (ignorar): "Perguntas prováveis da banca".

Dentro de cada versão, cada slide é um **bloco**:

```
**▶ Slide 2 · Introdução e contextualização** · *~1min20 (00:40 → 02:00)*

<parágrafo único com a fala completa daquele slide, naquela versão>
```

Variações estruturais reais a tratar:

- **Faixas de slide:** `**▶ Slides 6–7 · Fundamentação teórica** · *~1min20 (04:05 → 05:25)*` (en-dash `–`). Também `8–9`, `14–15`.
- **Metas de tempo embutidas:** `~40s`, `~1min20`, `~1min40`, e faixa de relógio `(00:40 → 02:00)`.
- **Glifo `▶`** no início do cabeçalho do slide.
- **Números por extenso na prosa** ("setenta por cento", "quarenta e três vírgula oitenta e oito por cento") — mas **dígitos** nas tabelas e nos códigos (`CWE-798`, `CWE-310 e 1213`).

---

## 2. Gramática de parsing (regras determinísticas)

Estado: o parser só interpreta blocos de slide **dentro** de uma seção `# VERSÃO N`. Tudo fora disso (front-matter, apêndice) é ignorado para fins de fala.

| Elemento | Regra / regex sugerida | Captura |
|---|---|---|
| Início de versão | `^#\s+VERS[ÃA]O\s+(\d+)\s*[—-]\s*(.+)$` | `version_id`, `tom` |
| Cabeçalho de slide | `^\*\*▶\s*Slides?\s+([\d–\-]+)\s*·\s*(.+?)\*\*\s*·\s*\*~?\s*(.+?)\*\s*$` | `faixa`, `título`, `timing` |
| Faixa de slide | `(\d+)\s*[–-]\s*(\d+)` ou `(\d+)` | `[início, fim]` |
| Meta de tempo | `~?\s*(\d+)\s*min\s*(\d+)?` ou `~?\s*(\d+)\s*s` | `target_seconds` |
| Faixa de relógio | `\((\d{2}:\d{2})\s*→\s*(\d{2}:\d{2})\)` | `clock_start`, `clock_end` |
| Corpo da fala | linhas não-vazias até o próximo cabeçalho/seção | `prosa` |
| Ignorar | seções `^##\s` de front-matter e `## Apêndice` | — |

Conversão de tempo: `~1min20` → `80` s; `~40s` → `40` s; `~1min40` → `100` s.

Robustez: aceitar en-dash `–`, hífen `-` e "a" em faixas; tolerar espaços; normalizar `▶` e espaços não-quebráveis.

---

## 3. Novo modelo de dados

```text
RoteiroDoc
 ├─ meta: { titulo, autor, orientador, curso, ano }
 ├─ versions: [ {id:1, tom:"Formal"}, {id:2,...}, {id:3,...} ]
 ├─ facts:  [ FactRow ]            # da tabela "Números que você não pode errar"
 └─ blocks: [ SlideBlock ]         # unificados entre as 3 versões

SlideBlock
 ├─ page_range: [start, end]       # ex.: [6,7]; cobre páginas do PDF
 ├─ title: str
 ├─ target_seconds: int           # meta de tempo do bloco
 ├─ clock: (start,end)            # opcional, para referência
 ├─ scripts: { 1: prosa_v1, 2: prosa_v2, 3: prosa_v3 }
 └─ points: [ KeyPoint ]           # derivados (ver §4) — alimentam matcher/UI

KeyPoint
 ├─ label: str                     # rótulo curto p/ o checklist
 ├─ variations: [str]              # 1..3 fraseados (um por versão) + forma canônica do fato
 ├─ is_fact: bool                  # número/código que não pode errar → peso alto
 └─ weight: float                  # 2.0 se is_fact, senão 1.0
```

> O `KeyPoint.variations` é **exatamente** a estrutura que o `matcher.py` já consome (`Topic.variations` → embeddings → cosseno máximo). Ou seja: depois de derivar os pontos, **o matcher não muda**. As 3 versões viram variações — implementando a decisão "juntar as 3".

---

## 4. Modelo semântico das 3 versões (o coração, adaptado)

Objetivo: transformar 3 parágrafos de prosa por slide em um **conjunto enxuto de ideias-chave**, cada uma com até 3 fraseados, sem inflar o checklist em 3×.

Pipeline de ingestão (offline, fora do caminho crítico):

1. **Segmentar** cada `prosa_vN` do bloco em sentenças.
2. **Embeddar** todas as sentenças do bloco (pool das 3 versões) com o mesmo e5-small do runtime.
3. **Agrupar (clustering) por similaridade** dentro do bloco (aglomerativo, cosseno > ~0,80): cada cluster = **uma ideia**, contendo seus fraseados nas 3 versões (1 a 3 sentenças). Isto é o "alinhamento" das versões — viável porque as 3 seguem a mesma sequência e conteúdo.
4. **Marcar fatos/peso alto:** clusters cujas sentenças contêm número/percentual/código (ver §5) viram `is_fact=True`, `weight=2.0`. Cruzar com a tabela "Números que você não pode errar" para reforço.
5. **Rotular** cada ideia (`label`): heurística = sentença mais curta do cluster ou suas 4–6 primeiras palavras; **opcional** = um LLM local gera rótulo de 3–5 palavras (offline, não no hot-path).
6. **Resultado:** `KeyPoint`s por slide. O `state.py`/UI usam exatamente como hoje (aberto → coberto → superficial), e a cobertura conta **ideias deduplicadas**, não sentenças cruas.

Em runtime (inalterado): cada sentença falada é comparada às ideias **não cobertas** do slide; cobre se atinge o limiar contra **qualquer** fraseado (qualquer versão) → honra "dizer em qualquer estilo conta".

> Alternativa minimalista (sem clustering): tratar cada sentença das 3 versões como um ponto e **deduplicar por similaridade** ao marcar cobertura. Mais simples, porém com checklist mais ruidoso. **Recomendado:** clustering (passo 3), que entrega o checklist enxuto que o usuário pediu ("ideias-chave + números").

---

## 5. Detecção de fatos/números (peso alto)

Os fatos são o que a banca mais cobra; não podem ser tratados como ideia comum.

- **Códigos e frameworks (dígitos no texto):** `CWE-\d+`, `CWE-699`, `OWASP Top 10`, `CWE Top 25`, `CWE-310`, `1213`, `CWE-798`.
- **Percentuais por extenso na prosa:** "setenta por cento", "noventa e dois por cento", "quarenta e três vírgula oitenta e oito por cento", "cem por cento", "sessenta por cento". → exigem **normalização número-por-extenso → dígito** (PT-BR).
- **Faixas:** "trinta e nove a quarenta e um por cento", "quarenta a sessenta por cento", "quatro a nove por cento".
- **Citações autor-ano:** "Pearce, 2022", "Dora, 2025", "Charoenwet, 2024", "Kudriavtseva, 2025".

**Risco crítico de matching:** o Whisper pode transcrever números como **dígitos** ("70%") ou **palavras** ("setenta por cento") dependendo do contexto, e a prosa de referência usa palavras. Sem normalização, "70%" falado pode não casar com "setenta por cento" de referência. **Mitigação:** uma etapa de normalização numérica (palavras↔dígitos) aplicada **tanto à referência quanto à transcrição** antes do embedding, e/ou casamento literal de fatos (regex) como sinal complementar à similaridade.

---

## 6. Tempo vs. alvo (de graça, do próprio roteiro)

Cada bloco traz `target_seconds`. Isso habilita, sem esforço adicional do usuário:

- **Ao vivo:** comparar `slide_time` com `target_seconds`; sinalizar amarelo quando ultrapassa o alvo, vermelho quando excede muito (ex.: > 1,3×).
- **Relatório:** "Slide 10: 1min52 (alvo ~1min30, +22s)". Distribuição de tempo por slide vs. metas; duração total vs. 12 min planejados.
- **Cartão de cronometragem:** a tabela "Cronometragem" do arquivo pode validar/preencher metas caso algum cabeçalho não as traga.

---

## 7. Mapeamento bloco ↔ páginas do PDF

O roteiro agrupa slides (`6–7`, `8–9`, `14–15`); o PDF tem 15 páginas. Regra:

- Cada `SlideBlock` cobre `page_range = [start, end]`.
- A página atual do PDF (índice do HUD) seleciona o bloco cujo intervalo a contém.
- Ao navegar 6→7 dentro de um bloco de faixa, o HUD mantém o **mesmo** checklist de ideias e a **mesma** meta de tempo (o tempo do bloco soma as duas páginas).
- Validação ao carregar: comparar `max(page_range.end)` com nº de páginas do PDF; avisar divergência (ex.: roteiro descreve até a página 15, PDF tem 15 → ok).

---

## 8. Exemplo trabalhado (com `ROTEIR_1.MD`)

**Bloco Slide 2 — "Introdução e contextualização"**, `target_seconds=80`, `page_range=[2,2]`.

Ideias derivadas (clusters das 3 versões) e fatos:

| Ideia (label) | Fraseados (V1/V2/V3 — resumo) | Tipo |
|---|---|---|
| Adoção desde Copilot/ChatGPT | "desde 2021… Copilot… ChatGPT" (3 versões) | ideia |
| **70% usam IA (92% EUA)** | "setenta por cento… noventa e dois por cento" | **fato (peso 2)** |
| **Ganho de produtividade ~30%** | "até trinta por cento" | **fato (peso 2)** |
| **~40% do código com vulnerabilidade (Pearce 2022)** | "quarenta por cento… Pearce… 2022" | **fato (peso 2)** |
| Lacuna: síntese inédita em português | "lacuna… em português… formação" | ideia |

**Bloco Slides 8–9 — "Metodologia"**, `target_seconds=80`, `page_range=[8,9]`. Ideias: natureza aplicada; descritiva/explicativa; qualitativa; bibliográfica; protocolo (Kitchenham/Wohlin); 6 bases; string em 3 eixos; análise de conteúdo. Fatos de peso alto: "Kitchenham e Charters, 2007", "Wohlin, 2014", lista das bases.

Isso mostra o resultado concreto: poucos pontos por slide, números como peso alto, e cada ponto cobrível em qualquer um dos 3 estilos.

---

## 9. Impacto no código (o que muda)

- [ ] **Reescrever `parser.py`** para a gramática §2 → `RoteiroDoc` (§3). Substitui o parser de `## Slide N` + bullets.
- [ ] **Etapa de ingestão semântica** (novo módulo, ex.: `keypoints.py`): segmentação → embeddings → clustering → fatos → `KeyPoint`s (§4–§5). Reusa o `SemanticMatcher`/e5-small.
- [ ] **Normalização numérica PT-BR** (palavras↔dígitos), aplicada à referência e à transcrição (§5).
- [ ] **`matcher.py`**: inalterado (consome `variations`). Apenas passa a receber os `KeyPoint`s derivados.
- [ ] **`state.py`**: usar `target_seconds` por bloco (tempo vs alvo) e cores baseadas no alvo; manter cobertura/superficial.
- [ ] **`pipeline.py`/`server.py`**: mapeamento página→bloco por faixa (§7); seletor de versão (mesmo com pooling, útil para mostrar o texto-guia da versão escolhida).
- [ ] **UI**: opcional — botão de versão (V1/V2/V3) só para exibir o texto-guia; a cobertura usa as 3 de qualquer forma.
- [ ] **`config.py`**: limiar de clustering, limiar de cobertura, fator de tempo (amarelo/vermelho).

---

## 10. Critérios de aceite

- O treinador **carrega `ROTEIR_1.MD` diretamente**, sem edição manual, e produz blocos corretos (15 páginas mapeadas; faixas 6–7, 8–9, 14–15 reconhecidas).
- Cada bloco traz `target_seconds` correto (Slide 1=40, Slides 8–9=80, Slide 11=100…).
- Falar a ideia em **qualquer** das 3 versões marca o ponto como coberto.
- Números ditos (por extenso ou dígito) casam com os fatos de referência após normalização.
- Checklist enxuto (poucas ideias por slide), com fatos sinalizados como peso alto.
- Tempo por slide é comparado ao alvo no relatório e ao vivo.

> **Princípio:** a ferramenta se molda ao jeito que o Kawê já escreve — 3 versões, prosa, metas de tempo. Nada de obrigar o usuário a reescrever o roteiro para a máquina.
