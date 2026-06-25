# Design System: Treinador Local de Apresentações de TCC

Este documento serve como a **única fonte da verdade visual** para o projeto. Ele rege o design de todas as telas (Setup, Ensaio e Relatório), priorizando o foco absoluto do apresentador.

---

## 1. Tema Visual & Atmosfera

A atmosfera é a de um **instrumento clínico e calmo, como um estúdio de arquitetura ou laboratório de precisão**. O design deve ser invisível durante o ensaio e expressivo nos momentos de setup e pós-ensaio.

### Calibração do Instrumento
*   **Density:** 4 (Espaçoso, respiração ampla nas telas de relatório e setup; limpo e focado no HUD).
*   **Variance:** 3 (Layout previsível, simetria nas áreas de foco, sem rotações ou desalinhamentos desnecessários).
*   **Motion:** 2 (Mínimo absoluto durante a fala; apenas transições rápidas de estado < 200 ms. Animações fluidas permitidas apenas no relatório).

---

## 2. Paleta de Cores & Papéis

A paleta adota uma base de cinzas neutros frios (Zinc/Slate) com um único acento suave e focado. **É expressamente proibido o uso de `#000000` puro ou tons neon de roxo/azul.**

*   **Canvas Background:** `#09090b` (Zinc-950) — Fundo de tela ultra-escuro, reduz a fadiga ocular.
*   **Surface Base:** `#18181b` (Zinc-900) — Superfície de painéis, cards e containers secundários.
*   **Surface Core:** `#27272a` (Zinc-800) — Elementos em foco, botões secundários ativos.
*   **Primary Text:** `#f4f4f5` (Zinc-100) — Títulos e textos de alta importância.
*   **Secondary Text:** `#a1a1aa` (Zinc-400) — Descrições, rótulos e metadados.
*   **Muted Border:** `rgba(255, 255, 255, 0.08)` — Linhas estruturais e divisores de 1px.
*   **Active Accent:** `#059669` (Emerald-600) — Único acento cromático. Usado para tópicos cobertos, botões principais e estados ativos. Saturação de ~72% (calmo, sem brilho excessivo).
*   **Warning State:** `#d97706` (Amber-600) — Para sinalizar cobertura superficial ou tempo excedido no slide.
*   **Alert State:** `#dc2626` (Red-600) — Para desvios de assunto ou alertas críticos.

---

## 3. Arquitetura Tipográfica

A tipografia deve passar precisão e modernidade. Toda a interface numérica (timers, similaridades) usa números mono-espaçados para evitar variações de largura na tela durante a atualização em tempo real.

*   **Display / Headlines:** `Outfit` (ou sem-serifa geométrico premium similar) com espaçamento de letras ajustado (`tracking-tight`).
*   **Body Text:** `Geist` (ou sans-serif neutro premium). Largura máxima da linha limitada a `65ch` para leitura confortável.
*   **Mono Space:** `Geist Mono` ou `JetBrains Mono`. **Obrigatório** para timers (`00:00`), percentuais de cobertura (`85%`) e valores de similaridade. Deve utilizar a regra CSS `font-variant-numeric: tabular-nums`.
*   **Tipografias Banidas:** `Inter`, `Roboto`, `Arial`, `Open Sans`, `Helvetica`, e fontes serifadas genéricas (`Times New Roman`, `Georgia`).

---

## 4. Estilo dos Componentes (Haptic UI)

Os elementos interativos devem parecer objetos físicos e táteis ("machined hardware"), usando a técnica de **Double-Bezel (Doppelrand)**.

### A. Estrutura Double-Bezel (Nested Architecture)
Para cards importantes e painéis na tela de Relatório e Setup:
*   **Outer Shell (Invólucro Externo):** Um container com fundo `rgba(255,255,255,0.03)`, borda externa `rgba(255,255,255,0.08)`, preenchimento interno (`p-2`) e raio generoso (`rounded-[2rem]`).
*   **Inner Core (Núcleo Interno):** O container do conteúdo real, com fundo `#18181b` (Zinc-900), sombra interna leve (`shadow-[inset_0_1px_1px_rgba(255,255,255,0.05)]`) e raio menor calculado para concentricidade perfeita (`rounded-[calc(2rem-0.5rem)]` = `rounded-[1.5rem]`).

### B. Botões & CTAs
*   Pílulas arredondadas (`rounded-full`) com espaçamento generoso (`px-6 py-3`).
*   **Button-in-Button (Trailing Icon):** Ícones de ação (como setas `↗` ou ícones de play) devem ficar dentro de um círculo interno próprio dentro do botão, alinhado à direita.
*   Feedback tátil: Redução leve de escala no estado ativo (`active:scale-[0.98]`).

### C. Inputs
*   Label acima do campo em `text-xs uppercase tracking-wider text-zinc-400`.
*   Fundo do input em `#09090b` (Zinc-950) com borda fina e foco indicado por anel na cor do acento (`#059669`).

### D. Estados de Feedback Visual (Loading / Empty / Error)
*   **Loading (Carregando):** Skeletons que mimetizam a estrutura real da interface com animação suave de shimmer. Sem spinners circulares genéricos.
*   **Empty (Vazio):** Ilustrações funcionais com linhas finas e instruções claras sobre como preencher os dados (carregar PDF/roteiro).
*   **Error (Erro):** Mensagens acionáveis inline na interface, explicando exatamente o que falhou (ex: "Dispositivo de microfone não encontrado"). Sem caixas de diálogo (`alert()`) intrusivas.

---

## 5. Princípios de Layout & Espaçamento

*   **Separação Clara:** Elementos nunca se sobrepõem. Cada bloco tem sua própria zona espacial clara.
*   **Whitespace Generoso:** Seções com paddings amplos (`py-16` a `py-24`) nas telas de Setup e Relatório para deixar o design respirar.
*   **Layout Assimétrico:** O painel de visualização do slide deve ser o elemento dominante na tela de ensaio, ocupando cerca de 70% da largura, enquanto o checklist de roteiro ocupa a barra lateral (30%).
*   **Alturas:** Seções principais utilizam `min-h-[100dvh]` para evitar o salto de altura do viewport no Safari mobile.

---

## 6. Filosofia de Movimento & Performance

*   **Regime do Ensaio (HUD ao vivo):** Motion estritamente bloqueado. Apenas mudanças de cor e estado imediatas ou com transição linear rápida (< 150 ms). Sem animações de entrada escalonadas ou loops de movimento contínuo enquanto o microfone estiver ativo.
*   **Regime de Relatório & Setup:** Transições fluidas usando curvas cúbicas personalizadas: `transition-all duration-500 ease-[cubic-bezier(0.16,1,0.3,1)]` (Ultra-suave, desaceleração progressiva).
*   **Performance GPU:** Animar apenas propriedades que utilizam aceleração gráfica (`transform`, `opacity`). Propriedades que causam reflow (`top`, `left`, `width`, `height`) são proibidas em transições.

---

## 7. Lista de Anti-Padrões Proibidos (Anti-Slop Guidelines)

1.  **Sem emojis** em qualquer parte da interface ou relatórios.
2.  **Sem a fonte `Inter`** ou fontes de sistema padrão no corpo de texto.
3.  **Sem cinzas puros sem vida ou pretos absolutos (`#000000`)** — usar a paleta Zinc especificada.
4.  **Sem brilhos neon ou sombras coloridas intensas** ao redor de botões.
5.  **Sem títulos com gradiente multicolorido excessivo** (um gradiente sutil de cinza para branco é permitido).
6.  **Sem textos de preenchimento ou clichês de IA** ("Elevate your presentation", "Seamless transcription", "Next-gen insights").
7.  **Sem dados inventados ou estatísticas fictícias** nos relatórios de teste (usar rótulos explícitos de `[métrica]` se o dado não existir).
8.  **Sem formatação `LABEL // ANO`** (ex: "TREINAMENTO // 2026").
9.  **Sem layouts de 3 colunas de cards idênticos** na horizontal (usar Bento Grid assimétrica ou layouts split).
