# TCC Presentation Trainer

Ferramenta local de treinamento para apresentações acadêmicas. Usa reconhecimento de fala (Whisper) e similaridade semântica (sentence-transformers) para acompanhar em tempo real quais tópicos do seu roteiro você já cobriu — sem enviar dados para nenhum servidor externo.

---

## Pré-requisitos

- Python 3.11+
- NVIDIA GPU com CUDA 12.1+ (recomendado) **ou** CPU (mais lento)
- ~4 GB de VRAM para o modelo `large-v3-turbo` (padrão)
- ~2 GB de espaço em disco para modelos — baixados automaticamente na primeira execução

---

## Instalação

```bash
git clone <url-do-repositorio>
cd tcc-presentation

python -m venv .venv

# Windows:
.venv\Scripts\activate

# Linux / macOS:
# source .venv/bin/activate
```

**Instale o PyTorch primeiro** (escolha uma opção):

```bash
# GPU — CUDA 12.1:
pip install torch --index-url https://download.pytorch.org/whl/cu121

# CPU (mais lento, sem GPU):
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

Em seguida, instale as demais dependências:

```bash
pip install -r requirements.txt
```

---

## Como usar

1. Prepare seu arquivo `roteiro.md` (veja formato abaixo ou use `examples/roteiro.md` como base)
2. Tenha seus slides em PDF prontos
3. Inicie o servidor:
   ```bash
   python -m src.server
   # ou:
   python src/server.py
   ```
4. A janela do app abre automaticamente. Clique em **Carregar Projeto**, selecione o PDF e o `roteiro.md`
5. Pressione **Espaço** para iniciar a gravação e comece a apresentar

---

## Formato do `roteiro.md`

```markdown
## Slide 1 — Título do Slide

- Tópico que você deve mencionar
- Variação A | Variação B | Variação C
- ! Tópico obrigatório (peso duplo na avaliação)
# Este é um comentário — ignorado pelo parser

## Slide 2 — Outro Slide

- Outro tópico
```

| Sintaxe | Efeito |
|---------|--------|
| `## Slide N` | Cabeçalho de slide — separa seções |
| `- tópico` | Tópico a cobrir na fala |
| `- a \| b` | Variações aceitas (sinônimos / paráfrases) |
| `- ! tópico` | Tópico de alto peso — conta em dobro |
| `# comentário` | Ignorado pelo parser |

Veja `examples/roteiro.md` para um roteiro completo de 5 slides (~10 minutos).

---

## Atalhos de teclado

| Tecla | Ação |
|-------|------|
| `Espaço` | Iniciar / Pausar gravação |
| `←` | Slide anterior |
| `→` | Próximo slide |

---

## Solução de problemas

**"CUDA não disponível" / ASR lento**
Reinstale o PyTorch com o índice correto para a sua versão de CUDA:
```bash
pip install torch --index-url https://download.pytorch.org/whl/cu121
```

**"Microfone não encontrado"**
Verifique as permissões de microfone nas configurações do sistema operacional. No Windows: Configurações > Privacidade > Microfone.

**Primeira execução demora muito**
Os modelos Whisper e sentence-transformers são baixados automaticamente. Espere 2–4 minutos dependendo da conexão.

**Erro ao abrir janela no Linux**
Instale as dependências do webview:
```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.0
```

---

## Estrutura do projeto

```
tcc-presentation/
├── src/
│   ├── server.py          # Servidor WebSocket + janela pywebview
│   ├── ui/                # Interface HTML/CSS/JS
│   └── core/
│       ├── asr.py         # Reconhecimento de fala (faster-whisper)
│       ├── audio.py       # Captura de microfone (sounddevice)
│       ├── matcher.py     # Similaridade semântica (sentence-transformers)
│       ├── parser.py      # Parser do roteiro.md
│       ├── pipeline.py    # Orquestração VAD + ASR + matching
│       ├── state.py       # Estado da sessão e cobertura de tópicos
│       └── config.py      # Configurações globais
├── examples/
│   └── roteiro.md         # Roteiro de exemplo (5 slides, ~10 min)
├── tests/                 # Testes unitários
├── runs/                  # Logs de sessões (gerado em tempo de execução)
├── requirements.txt
└── README.md
```
