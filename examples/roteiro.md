# Roteiro de Exemplo — TCC: Detecção de Anomalias em Séries Temporais com Redes Neurais
# Apresentação de ~10 minutos | 5 slides
#
# Formato suportado:
#   ## Slide N    → cabeçalho de slide (obrigatório)
#   - tópico      → tópico a ser coberto na fala
#   - a | b       → variações aceitas (pipe separa sinônimos/paráfrases)
#   - ! tópico    → tópico de peso duplo (obrigatório mencionar)
#   # comentário  → ignorado pelo parser

## Slide 1 — Introdução e Motivação

# Apresentação pessoal + contexto do trabalho
- ! Detecção de anomalias em séries temporais
- Aplicações em infraestrutura e sistemas distribuídos
- Problema de dados não rotulados | ausência de rótulos no mundo real
- Motivação pelo aumento de incidentes em produção | falhas silenciosas em ambientes cloud

## Slide 2 — Revisão de Literatura e Trabalhos Relacionados

# Contextualizar o leitor antes de apresentar a proposta
- ! Autoencoders para detecção de anomalias não supervisionada
- LSTM-AE | Long Short-Term Memory Autoencoder
- Isolation Forest como baseline clássico | algoritmo baseado em árvores de isolamento
- Limitações dos métodos tradicionais com dados multivariados
- Prophet do Meta | modelos aditivos de séries temporais

## Slide 3 — Metodologia

# Este slide é o coração da apresentação — mais tempo aqui
- ! Arquitetura proposta: LSTM Autoencoder com limiar adaptativo
- Pipeline de pré-processamento | normalização e janelamento das séries
- Erro de reconstrução como pontuação de anomalia | reconstruction error
- ! Estratégia de threshold dinâmico baseada em percentil
- Conjunto de dados SMAP e MSL da NASA | datasets públicos de telemetria espacial
- Divisão treino e teste sem sobreposição temporal

## Slide 4 — Resultados e Análise

- ! F1-Score de 0.87 no dataset SMAP | desempenho superior ao baseline
- Comparação com Isolation Forest e OCSVM | One-Class SVM
- Redução de falsos positivos em 34% frente ao método anterior
- Visualização das anomalias detectadas no tempo
- Limitação: sensibilidade ao tamanho da janela temporal | window size

## Slide 5 — Conclusão e Próximos Passos

- ! Contribuição principal: limiar adaptativo melhora precisão sem rótulos
- Código disponível no GitHub | repositório público
- Trabalhos futuros: aplicação em dados de monitoramento de redes | APM
- Extensão para detecção online em tempo real | streaming de dados
- Agradecimentos à orientadora e à banca
