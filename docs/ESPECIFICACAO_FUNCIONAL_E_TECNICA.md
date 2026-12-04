# Especificação funcional e técnica — Analisador de Estoque

> **Documento normativo do produto.** Descreve como o sistema deve funcionar, conforme as decisões de negócio e arquitetura aprovadas até 15/11/2026. Não confundir especificação com implementação concluída: a seção 17 registra divergências e pendências encontradas no código.
>
> **Repositório:** Heros574/Analisador-de-Estoque  
> **Branch de referência analisada:** main  
> **Commit analisado:** 03eea2e8e50c7ae0c17f1ae74bf155a526ae1a78 (14/11/2026)  
> **Banco operacional planejado:** Supabase / PostgreSQL  
> **Aplicação:** Windows Desktop — Python, PySide6, QtWebEngine, React e TypeScript

---

## 1. Objetivo do sistema

O Analisador de Estoque é uma aplicação desktop para apoiar a gestão operacional do estoque do armazém. Seu objetivo é consolidar cadastro, posição física, saldos do ERP e histórico de faturamento para:

- visualizar a situação atual do estoque e a ocupação do armazém;
- identificar excesso, ruptura, saldo negativo e produtos sem informação confiável de saldo;
- classificar produtos por relevância de venda, tanto por volume quanto por valor;
- calcular demanda, estoque de segurança, ponto de ressuprimento e necessidade de reposição;
- recomendar quantidades de transferência/compra considerando demanda, estoque disponível, reservas, trânsito, normas e elegibilidade;
- permitir manutenção de cadastro, endereçamento e parâmetros operacionais;
- importar arquivos de origem com validação, prévia, rastreabilidade e proteção contra duplicidade;
- disponibilizar relatórios exportáveis e histórico de operações.

O sistema deve transformar planilhas e extratos operacionais em uma base estruturada e auditável. A interface não deve se tornar uma segunda fonte de regras: os cálculos precisam estar centralizados no domínio Python e cobertos por testes.

### 1.1 Princípios fundamentais

1. **Supabase é a fonte operacional única.** O SQLite foi a persistência da versão anterior e pode continuar existindo como apoio isolado de testes ou referência histórica, mas não deve participar dos fluxos normais do aplicativo final.
2. **Faturamento é histórico; estoque é fotografia atual.** Não reconstruir estoque atual somando snapshots antigos. Não é requisito manter histórico mensal de como o galpão estava fisicamente.
3. **Ausência não é zero.** Um campo nulo ou vazio não pode ser convertido silenciosamente em zero quando isso muda o significado operacional.
4. **Separar as parcelas do estoque.** Físico, reservado e em trânsito devem permanecer identificáveis e auditáveis.
5. **Uma regra, uma implementação.** A UI apresenta resultados; a camada de domínio calcula.
6. **Importações precisam ser rastreáveis e idempotentes.** Reprocessar o mesmo arquivo não pode duplicar eventos ou apagar dados válidos.
7. **Não inventar dados.** Campo ausente na origem deve ser preservado ou sinalizado, e não preenchido com um valor fictício.
8. **Falha precisa ser explícita.** A interface nunca deve anunciar sucesso se a transação não foi confirmada no banco.
9. **Planilhas originais são somente leitura.** Toda análise ou transformação de planilha deve ocorrer em cópia.

---

## 2. Escopo funcional

O produto deve cobrir os seguintes módulos:

| Módulo | Responsabilidade |
|---|---|
| Painel | Visão consolidada, indicadores, gráficos e detalhamento |
| Produtos | Cadastro mestre, atributos, status e edição manual |
| Importação | Seleção, leitura, prévia, validação, aplicação e histórico |
| Reposição | Análise por SKU, elegibilidade, necessidade e recomendação |
| Normas | Norma de transferência e parâmetros de paletização |
| Posições | Endereçamento, capacidade e vínculo de produtos a locais |
| Giro / ABC | Demanda, indicadores de venda e classificação ABC |
| Relatórios | Consulta e exportação de informações operacionais |
| Sobre / Atualizações | Versão, diagnóstico, atualização do aplicativo e informações do sistema |

O produto é desktop Windows. A UI React é executada dentro do QtWebEngine e conversa com o backend Python por QWebChannel. A interface clássica PySide6 pode existir como alternativa de compatibilidade, mas não deve divergir nas regras de negócio.

---

## 3. Arquitetura desejada

### 3.1 Visão geral

Fluxo de leitura:

React/TypeScript → QWebChannel → PonteWeb → Fachada → Serviços → Domínio/Repositórios → Supabase REST/PostgREST → PostgreSQL.

Fluxo de escrita:

React/TypeScript → QWebChannel → PonteWeb → Fachada → Serviço de aplicação → Repositório de escrita → RPC transacional no PostgreSQL.

A camada Python é responsável por orquestrar o sistema. O banco é responsável por persistência, integridade relacional, políticas de acesso e transações. A camada de domínio é responsável pelas regras matemáticas e operacionais.

### 3.2 Responsabilidade de cada camada

**Frontend React**
- Renderizar páginas, tabelas, cartões, filtros, formulários e gráficos.
- Solicitar operações ao backend pela ponte.
- Exibir carregamento, sucesso, avisos e erros retornados pelo backend.
- Não consultar o Supabase diretamente.
- Não armazenar chaves privilegiadas.
- Não duplicar cálculos de reposição ou ABC.

**PySide6 / QtWebEngine**
- Criar a janela desktop e hospedar a aplicação web.
- Gerenciar ciclo de vida da aplicação, autenticação e sessão.
- Expor a ponte QWebChannel.
- Abrir diálogos nativos para seleção de arquivos e operações de desktop.
- Não conter regras de cálculo duplicadas.

**PonteWeb**
- Expor métodos Python ao React.
- Validar e serializar argumentos e resultados.
- Converter exceções em erros compreensíveis para a UI.
- Não acessar tabelas diretamente nem calcular indicadores.

**Fachada**
- Ser o ponto único de entrada da UI no backend.
- Coordenar serviços e repositórios.
- Aplicar validações de aplicação.
- Invalidar caches após gravações.
- Traduzir os resultados para estruturas de apresentação.
- Não concentrar SQL nem fórmulas de negócio.

**Serviços**
- Orquestrar operações completas, como carregar dados, importar, calcular reposição, gerar relatórios e exportar.
- Coordenar múltiplos repositórios.
- Não duplicar regras matemáticas.

**Domínio**
- Conter modelos e funções puras em rules.py.
- Implementar as fórmulas legadas e as regras operacionais de 2026.
- Não depender de interface, rede ou banco.
- Ter testes unitários para cada regra.

**Repositórios**
- Concentrar consultas e conversões de dados.
- Separar leitura e escrita.
- Não decidir regras de negócio.
- Tratar paginação do PostgREST e conversões de tipos.
- Detectar inconsistências na origem sem escondê-las.

**Supabase**
- PostgreSQL como fonte persistente.
- RLS para controlar leitura.
- Escrita por RPCs autorizadas.
- Constraints, índices, chaves estrangeiras e views para integridade e consultas.
- Nenhuma credencial administrativa dentro do aplicativo.

### 3.3 Regras arquiteturais obrigatórias

- A UI não acessa banco diretamente.
- O frontend não usa cliente Supabase.
- Nenhuma fórmula deve ser implementada em React, SQL e Python ao mesmo tempo sem uma justificativa explícita.
- Operações que alteram várias tabelas devem ocorrer em uma única RPC transacional.
- Repositórios devem ser substituíveis sem exigir alteração das regras de domínio.
- Não manter SQLite como fallback silencioso quando o Supabase falhar.
- Se a carga inicial do Supabase falhar, a aplicação deve informar o problema e impedir o uso de telas que dependam de dados incompletos.
- Nenhum fluxo deve simular dados reais para preencher cartões ou tabelas vazias.

---

## 4. Modelo conceitual dos dados

### 4.1 Entidades principais

**Empresa**
- Representa a empresa/filial associada ao cadastro e aos movimentos.
- O estoque e o faturamento precisam ser filtrados pela empresa operacional correta.
- Não assumir que o identificador de empresa do cadastro é igual ao identificador usado no estoque ou no faturamento.

**Produto**
- Entidade mestre identificada por SKU.
- Deve armazenar descrição, unidade, status cadastral, tipo, terceirização, peças por unidade, cubagem, peso, palete e dimensões cadastrais.
- Cada produto possui no máximo um grupo de produto e uma linha de produto.
- Um produto pode possuir várias localizações.
- Campos manuais precisam ser rastreados para que uma importação não sobrescreva uma edição deliberada.

**Estoque atual**
- Fotografia operacional mais recente por empresa e SKU.
- Deve conter, separadamente:
  - estoque físico;
  - quantidade reservada;
  - quantidade em trânsito;
  - faturamento do período, quando fornecido;
  - data de referência/vintage;
  - origem do dado.
- Não manter snapshots históricos como requisito operacional.
- A coluna disponível, se armazenada, é derivada/conferência; a posição operacional deve ser calculada pela regra definida neste documento.

**Faturamento**
- Fato histórico de vendas/movimentos faturados.
- Cada linha deve preservar data, SKU, empresa, quantidade/volume, valores, nota, sequência, parceiro, grupo de faturamento, tipo de operação e flag triangular, quando disponíveis.
- O faturamento alimenta demanda, ABC e ranking de vendas.
- A tabela não deve ser confundida com o saldo atual.

**Grupo de produto e linha de produto**
- Dimensões cadastrais do produto.
- Relação de um grupo e uma linha para cada produto, conforme o modelo cadastral aprovado.
- Não confundir com grupo de faturamento.

**Grupo de faturamento**
- Dimensão associada ao evento de faturamento.
- Não é sinônimo de grupo de produto.
- Deve ser preservada no fato de faturamento para permitir análises comerciais por grupo de faturamento.

**Parceiro**
- Dimensão associada ao faturamento, quando o código de parceiro estiver disponível.

**Localização**
- Representa o endereço físico do armazém, identificado por rua, nível e posição.
- Deve armazenar os parâmetros físicos do endereço, como capacidade e observação, quando aplicáveis.

**Produto-localização**
- Tabela associativa N:N.
- Um SKU pode ocupar várias posições; uma posição pode ter vínculos conforme a regra operacional definida.
- Campos próprios do vínculo, como unidade, confirmação e override de capacidade, não devem ser confundidos com atributos globais do SKU.

**Configuração de paletização**
- Relaciona SKU/unidade às dimensões e parâmetros de paletização.
- Armazena laço, altura, norma de palete, uso por pallet, norma de transferência e indicação de norma personalizada.
- Norma de palete e norma de transferência são grandezas diferentes.

**Parâmetros ABC**
- Armazena os limites de classificação por métrica.
- Os limites aprovados são A até 80% e B até 95%.

**Histórico de importações**
- Registra arquivo, origem, hash, estratégia, usuário, início/fim, contagens, resultado e erro.
- Uma importação precisa ter estado inequívoco: em andamento, sucesso ou erro.
- O hash do arquivo precisa ter unicidade no escopo de importação definido.

**Inconsistências**
- Registra divergências detectadas durante importações e leituras, com origem, SKU, tipo, detalhes, severidade, estado e vínculo com a execução que as detectou.

### 4.2 Tabelas e objetos Supabase esperados

O modelo observado no projeto inclui, entre outros:

- empresa
- produtos
- estoque_atual
- faturamento
- grupo_produto
- linha_produto
- grupo_faturamento
- parceiro
- localizacao
- produto_localizacao
- configuracao_paletizacao
- parametros_curva_abc
- historico_importacoes
- inconsistencias_importacao
- config_app
- log_inconsistencias
- vw_curva_abc
- vw_curva_abc_auditoria

A nomenclatura e as colunas efetivamente instaladas devem ser verificadas contra as migrações e o schema real antes de qualquer alteração. Este documento define o significado funcional, não substitui uma migration versionada.

### 4.3 Nulos e semântica dos dados

- Estoque físico nulo significa **sem saldo informado**, não estoque zero.
- Estoque físico igual a zero significa **saldo zero explícito**.
- Estoque negativo é uma condição anômala que precisa permanecer visível.
- Reserva negativa não pode aumentar artificialmente a disponibilidade. A regra aprovada é tratá-la como zero para o cálculo e registrar uma inconsistência.
- Campo não fornecido em um extrato não deve apagar o valor existente.
- Campo fornecido explicitamente com zero deve ser interpretado como zero.
- Não usar COALESCE para zero em campos cujo nulo tenha significado de ausência.
- Valores monetários e quantitativos devem manter precisão no armazenamento e nos cálculos intermediários.

---

## 5. Fontes de dados e importações

### 5.1 Fontes previstas

1. **Cadastro de Produtos.xlsx** — fonte de cadastro mestre e atributos cadastrais.
2. **Faturamento 2026.xlsx** — fonte oficial dos eventos de faturamento usados nas análises de demanda e ABC de 2026.
3. **Extrato de estoque virtual Sankhya** — fonte de atualização do estoque operacional e das parcelas fornecidas pelo ERP.
4. **Planilha operacional padrão** — fonte de posições, normas, giro e carteira, conforme as abas disponíveis.
5. **Edições manuais no aplicativo** — fonte de atributos operacionais explicitamente mantidos pelo usuário.

A origem de cada campo precisa ser conhecida. Uma importação não pode sobrescrever um valor manual sem que a estratégia escolhida permita isso.

### 5.2 Fluxo de importação

1. Usuário seleciona o arquivo.
2. Backend identifica o formato e a origem.
3. Leitor valida estrutura, abas, cabeçalhos e campos obrigatórios.
4. Valores são normalizados.
5. Backend monta uma prévia sem gravar dados.
6. Prévia apresenta novos, existentes, duplicados, inválidos, avisos e contagens por domínio.
7. Usuário escolhe a estratégia de conflito.
8. Usuário confirma a aplicação.
9. Backend calcula hash, prepara payloads e executa a operação transacional.
10. Banco confirma a gravação e o histórico recebe o resultado.
11. Backend recarrega os dados afetados e invalida caches.
12. UI só apresenta sucesso após confirmação explícita da transação.

Em qualquer falha, a interface deve exibir erro e não pode apresentar contagens zeradas como se a importação tivesse sido concluída.

### 5.3 Estratégias de conflito

- **Preservar edições manuais (padrão):** atualizar os campos vindos da fonte, mantendo os campos marcados como editados manualmente.
- **Sobrescrever com a planilha:** atualizar os campos cobertos pela origem, respeitando apenas as regras de integridade e os campos que não fazem parte daquela fonte.
- **Manter cadastros existentes:** não sobrescrever produtos já cadastrados; inserir somente novos registros e os dados operacionais que forem explicitamente permitidos.

A lista de campos manuais deve ser mantida pelo backend/banco, e não aceita cegamente do JSON enviado pelo frontend. A estratégia deve ser validada no servidor.

### 5.4 Regras de leitura de planilhas

- Não executar macros VBA.
- Interpretar números em formatos brasileiros e internacionais.
- Tratar sentinelas de erro do Excel como ausência de valor.
- Remover espaços excedentes de textos.
- A primeira ocorrência de um SKU na aba principal prevalece; ocorrências seguintes são duplicadas.
- Descrição é obrigatória para criação de produto.
- Se a descrição estiver vazia na aba principal, buscar nas abas auxiliares.
- Prioridade de descrição documentada no leitor: Carteira, Posição, Norma, Giro e Plan1; a última descrição não vazia nessa sequência prevalece.
- SKU encontrado somente em aba auxiliar pode gerar cadastro mínimo se possuir descrição.
- SKU sem descrição em nenhuma fonte é inválido e não deve ser importado.
- A prévia e a aplicação devem compartilhar as mesmas regras de classificação.

### 5.5 Importação Sankhya

- Aceitar .xls, .xlsx e .csv nos layouts suportados.
- Detectar cabeçalho por CODPROD e DESCRPROD, com tolerância a variações de caixa, acento e espaços.
- Mapear código, descrição, empresa, estoque, reservado, disponível, faturado e unidade quando presentes.
- Agregar linhas do mesmo produto conforme a regra de consolidação do relatório.
- Descartar registros de empresas/situações que não pertençam ao escopo operacional e informar a quantidade descartada.
- Campo ausente no relatório significa não atualizar aquele campo.
- Extrair a data/hora de emissão do extrato e guardar o vintage.
- Se o extrato novo for mais antigo que o último carregado, alertar o usuário antes da aplicação.
- A importação não pode transformar ausência de saldo em zero.

### 5.6 Importação de faturamento 2026

- Preservar rastreabilidade do arquivo e das linhas importadas.
- A deduplicação deve usar uma chave de negócio estável, não apenas comparação aproximada.
- Duplicatas exatas não entram duas vezes nos agregados operacionais.
- Operações triangulares devem permanecer identificadas como booleano true/false.
- Triangulares são preservadas para auditoria, mas excluídas das análises operacionais de demanda e ABC.
- A flag triangular não deve ser inferida por texto fora do processo de leitura/normalização.
- Importações repetidas do mesmo arquivo devem ser bloqueadas por hash; importações parcialmente sobrepostas devem ser protegidas por chave única de evento.

### 5.7 Importação idempotente e atomicidade

- A mesma execução não pode criar duas cargas com o mesmo hash.
- A chave única do faturamento deve impedir duplicidade de evento.
- O estoque atual deve ser atualizado como snapshot, não somado ao valor anterior.
- Posições e normas devem ser atualizadas segundo a semântica de snapshot do arquivo.
- A substituição de vínculos de localização só é permitida quando o arquivo representa o conjunto completo de vínculos que deve permanecer para aquele SKU.
- A RPC deve validar estratégia, payload, usuário e escopo.
- Erro em qualquer etapa deve resultar em rollback de todos os dados daquela execução.
- O estado de erro precisa sobreviver ao rollback da carga, usando uma estratégia de registro de falha que não seja revertida junto com a transação principal.
- O backend deve interpretar retorno ok=false como exceção/falha, nunca como sucesso com resumo vazio.

---

## 6. Regras operacionais de estoque

### 6.1 Posição de estoque

As três parcelas são mantidas separadas:

- Físico: quantidade presente no galpão, incluindo o que está reservado.
- Reservado: quantidade comprometida em pedidos confirmados.
- Em trânsito: quantidade que já está a caminho e pode ser considerada na posição operacional conforme a regra definida.

A posição operacional é:

IP = físico − reservado + em trânsito

A reserva não pode ser subtraída duas vezes. O faturamento concluído deve sair da reserva. A coluna disponível do ERP pode ser usada para conferência, mas não deve substituir silenciosamente o cálculo canônico.

### 6.2 Estados de estoque

Cada SKU deve ser classificado em um estado mutuamente exclusivo:

| Estado | Significado | Tratamento |
|---|---|---|
| Normal | Saldo positivo informado e sem inconsistência negativa | Participa das análises |
| Zero | Saldo zero explícito | Participa de ruptura e reposição se elegível |
| Sem saldo | Origem não informou saldo | Não presumir zero; bloquear recomendação baseada em saldo presumido |
| Negativo | Físico, disponível ou reserva em condição negativa | Exibir alerta e exigir investigação |

Regra de exclusão das contas:
- Sem saldo e sem venda registrada: permanece cadastrado, mas fica fora dos indicadores operacionais de estoque e da tela de reposição.
- Sem saldo e com venda: permanece visível nas análises de demanda, mas não recebe recomendação de transferência baseada em saldo presumido.
- Saldo zero explícito não é excluído.

### 6.3 Status cadastrais

- ATIVO: participa da curva ABC operacional e pode ser elegível à reposição.
- INATIVO: permanece no cadastro e histórico, mas não gera nova transferência.
- RACIONALIZAÇÃO: permanece para análise, mas não gera nova transferência.
- EXPORTAÇÃO: deve ficar separado do estoque doméstico e não gerar transferência doméstica.
- LEGADO: produto histórico/cadastral preservado, mas fora de demanda, ABC e reposição.

A normalização dos textos de status deve tolerar acentos e diferenças de caixa, sem alterar o significado.

### 6.4 Elegibilidade de transferência

Um produto só pode receber recomendação operacional se:
- estiver em status elegível;
- possuir saldo informado;
- possuir localização operacional;
- possuir norma de paletização/transferência válida;
- pertencer ao escopo de empresa/estoque selecionado.

Quando não elegível, o produto continua consultável e a UI deve apresentar o motivo do bloqueio.

### 6.5 Endereçamento N:N

- Um SKU pode estar em mais de uma localização.
- Para a tela de reposição, que apresenta uma linha por SKU, agregar os vínculos do SKU.
- Capacidade agregada = soma das capacidades dos vínculos/posições aplicáveis.
- Endereço representativo = menor combinação de rua, nível e posição.
- A agregação não pode descartar vínculos adicionais nem alterar a quantidade física.
- Se a operação passar a exigir visão por endereço, criar uma visão separada SKU × posição em vez de alterar silenciosamente o significado da linha consolidada.

### 6.6 Normas

- Norma de palete = laço × altura.
- Norma de transferência é o valor efetivamente usado na conversão da necessidade em paletes/volumes.
- Se a opção de norma personalizada estiver ativa, usar a norma personalizada; caso contrário, usar a norma padrão aplicável.
- Norma ausente ou igual a zero impede conversão confiável em paletes e deve gerar alerta.
- Não preencher laço/altura com zero só porque o payload não trouxe o valor.

---

## 7. Demanda e Curva ABC 2026

### 7.1 Janela operacional

A base operacional de referência é o faturamento de 2026. A janela estatística aprovada para as métricas trimestrais é 01/08/2026 a 31/10/2026, totalizando 92 dias corridos.

Os cálculos de demanda, ABC, estoque de segurança, ROP e recomendação devem usar exclusivamente a fonte oficial de faturamento 2026 quando ela estiver carregada. Os registros legados de giro podem ser preservados para auditoria, mas não devem contaminar os cálculos atuais.

A janela deve ser tratada como parâmetro explícito. Se o período mudar, atualizar início, fim, quantidade de dias, rótulos da interface e testes em conjunto. Não usar uma view móvel e uma janela fixa no Python sem garantir que ambas representem o mesmo período.

### 7.2 Deduplicação e operações triangulares

- Duplicatas exatas: excluir dos agregados, preservando rastreabilidade quando a estrutura permitir.
- Triangulares: manter a flag booleana; excluir dos agregados operacionais.
- A contagem de eventos brutos, eventos deduplicados e eventos triangulares deve ser auditável.
- Nunca converter triangular nulo em true. A ausência deve seguir o padrão false, salvo regra de origem diferente formalmente aprovada.

### 7.3 Curva ABC dupla

Existem duas curvas independentes:

1. **ABC por volume:** usa a quantidade/volume vendido.
2. **ABC por valor:** usa o valor total vendido com imposto.

Limites aprovados:
- Classe A: acumulado até 80%.
- Classe B: acumulado acima de 80% e até 95%.
- Classe C: restante acima de 95%.

Procedimento:
1. Considerar somente SKUs com status ATIVO no universo operacional.
2. Somar a métrica de cada SKU na janela.
3. Ordenar em ordem decrescente; desempatar por código de SKU.
4. Calcular percentual individual e percentual acumulado.
5. Atribuir classe conforme os limites.
6. SKUs ativos sem venda ficam em C, sem ranking de venda.
7. Produtos não ativos permanecem disponíveis para auditoria, mas não entram no denominador da curva operacional.

O seletor da interface alterna entre Volume e Valor. O padrão para decisões de transferência é Volume. A troca do critério ABC não pode alterar os indicadores físicos de ocupação, paletes ou saldo.

### 7.4 Indicadores de demanda

Para cada SKU:
- quantidade anual;
- valor anual;
- quantidade no trimestre;
- valor no trimestre;
- média mensal por quantidade;
- média mensal por valor;
- demanda média diária;
- desvio padrão diário;
- dias com venda;
- dias sem venda;
- ADI;
- coeficiente de variação diário;
- classificação de demanda intermitente;
- ABC por volume e por valor.

Demanda média diária:

d̄ = quantidade vendida na janela / 92

Desvio padrão:
- amostral, denominador n−1;
- calculado sobre todos os 92 dias;
- dia sem venda vale 0;
- com menos de duas observações, desvio indefinido (None), não zero silencioso;
- precisão mantida durante os cálculos.

Intermitência:
- dias sem venda = D − dias com venda;
- ADI = D / dias com venda, quando houver venda;
- CV diário = sigma / média diária, quando média positiva;
- sinalizar intermitência quando ADI > 1,32 ou pelo menos 80% dos dias forem sem venda.

### 7.5 Parâmetros de reposição estatística

Parâmetros aprovados:
- Lead time L = 3 dias.
- Período de revisão/cobertura R = 7 dias.
- Nível de serviço = 95%.
- Fator z = 1,645.
- Janela estatística D = 92 dias.

Estoque de segurança:

ES = z × sigma × √L

Ponto de ressuprimento:

ROP = d̄ × L + ES

Estoque-alvo:

S = d̄ × (L + R) + ES

Necessidade líquida:

Q = max(0, S − IP), acionada quando IP ≤ ROP.

O valor de R representa sete dias, e não sete meses nem sete ciclos de importação. Todas as grandezas devem estar na mesma unidade temporal diária.

O lead time padrão é global, com possibilidade de override por SKU quando o campo estiver disponível e validado. O múltiplo de compra padrão é 1.

### 7.6 Arredondamento e conversão

- Manter precisão total nas etapas intermediárias.
- Aplicar ceil somente à quantidade final recomendada em volumes/unidades inteiras.
- Converter volumes para paletes pela norma efetiva.
- Não arredondar para palete inteiro por padrão, salvo regra operacional explicitamente ativada.
- Exibir valores com precisão adequada, sem reutilizar valores arredondados para novos cálculos.

---

## 8. Regras legadas da planilha

As fórmulas da planilha original continuam relevantes para os campos e consolidações que não foram substituídos pelo modelo estatístico de 2026. Devem permanecer centralizadas em domain/rules.py e cobertas pelas comparações golden.

Principais relações documentadas:

- Norma de palete = laço × altura.
- Giro diário legado = venda média mensal / 30.
- Estoque de segurança legado = dias de estoque × giro diário.
- Déficit em paletes = max(estoque de segurança − estoque virtual, 0) / norma de transferência.
- Excedente legado sobre capacidade = max(estoque − capacidade, 0).
- Excedente sobre demanda de cobertura = max(estoque virtual − estoque de segurança, 0).
- Capacidade total calculada de uma posição = capacidade + norma de palete × 3.
- Overloading no nível 0 = max(estoque − capacidade, 0); nos demais níveis = max(estoque − norma, 0).
- Projeção legada = confirmação de pallets × norma de transferência + estoque virtual.
- Volumes de pedido = confirmação de pallets × norma de palete.
- Cubagem de pedido = confirmação de pallets × norma de palete × cubagem unitária, com arredondamento de apresentação a duas casas.

A regra estatística de 2026 passa a ser a fonte operacional para demanda e recomendação quando os dados oficiais de 2026 estiverem disponíveis. Não misturar o giro legado com a demanda oficial.

---

## 9. Painel e indicadores

O painel deve apresentar exatamente 12 indicadores, com um único dado principal por cartão:

1. Ocupação atual.
2. Ocupação projetada.
3. Paletes ocupados.
4. Paletes disponíveis.
5. Venda média/mês.
6. Estoque excedente.
7. Disponibilidade negativa.
8. Ocupação física.
9. Itens com déficit.
10. Compra recomendada.
11. Mais vendido (média/mês).
12. Menos vendido (média/mês).

O total de produtos ativos aparece de forma compacta na faixa de atualização, não como um décimo terceiro cartão.

### 9.1 Capacidade e ocupação: conceitos distintos

**Capacidade calculada das posições**
- Derivada das regras da planilha, em unidades de cada produto.
- Capacidade total = soma da capacidade calculada de todas as posições.
- Ocupação atual e projetada usam a métrica de unidades da planilha.

**Capacidade física do armazém**
- Piso: 90 paletes.
- Gôndolas: 558 paletes.
- Total físico: 648 paletes.
- Paletes ocupados = soma dos paletes calculados das posições.
- Paletes disponíveis = max(648 − paletes ocupados, 0).
- Ocupação física = paletes ocupados / 648.

A capacidade de 648 paletes é um parâmetro informado pela operação e não deve ser deduzida da capacidade calculada das posições.

### 9.2 Critérios dos indicadores

- Estoque excedente: produtos cujo estoque virtual supera a demanda de cobertura/estoque de segurança.
- Disponibilidade negativa: produtos com disponibilidade ou posição operacional negativa, apresentados separadamente dos itens com déficit.
- Itens com déficit: produtos com déficit positivo e estoque virtual não negativo.
- Compra recomendada: soma das quantidades recomendadas em volumes, considerando somente linhas elegíveis.
- Mais vendido e menos vendido: produto de maior/menor venda média mensal na métrica selecionada; mostrar nome e SKU e informar a unidade/métrica.
- Contadores de produtos devem respeitar a regra de elegibilidade e exclusão de produtos fora das contas.
- Agregados físicos de posição devem preservar a regra de consolidação definida para as posições.

### 9.3 Interação

- Todos os cartões são clicáveis.
- O clique abre detalhe dedicado com valor, critério e registros que compõem o indicador.
- A tabela de detalhe deve permitir busca, ordenação e filtro.
- Os gráficos ABC devem permitir abrir a lista de produtos por classe.
- O gráfico Top 10 deve permitir consultar descrição completa e valor ao passar o mouse ou tocar.
- O seletor ABC altera apenas as métricas de venda/ABC e os rankings associados.

Layout planejado:
- Mais vendido e Menos vendido em destaque na faixa superior, lado a lado.
- Os dez indicadores restantes em três fileiras: 4 + 3 + 3.
- Cartões com hierarquia visual consistente e sem misturar várias métricas principais no mesmo cartão.

---

## 10. Tela de reposição

A tela deve apresentar uma linha consolidada por SKU e, no mínimo:

- SKU e descrição;
- status cadastral;
- classe ABC selecionada;
- localização representativa;
- capacidade agregada;
- norma de palete;
- norma de transferência;
- estoque físico;
- reservado;
- em trânsito;
- posição de estoque;
- estoque de segurança;
- ROP;
- estoque-alvo;
- déficit/necessidade;
- sugestão em paletes;
- sugestão em volumes;
- cubagem, quando disponível;
- elegibilidade;
- alertas e motivo de bloqueio.

A recomendação precisa permitir rastrear como o resultado foi obtido. Não esconder produtos bloqueados: eles devem continuar visíveis com o motivo, conforme o filtro/tela apropriado.

Histórico de reposições deve registrar SKU, data, quantidade, unidade/paletes, cubagem, valor e usuário, se essa operação fizer parte do fluxo de confirmação adotado. O histórico de reposições não substitui o estoque atual.

---

## 11. Telas de cadastro e manutenção

### Produtos
- Listar, pesquisar, filtrar, criar e editar produtos.
- Exibir status, grupo de produto, linha, empresa e atributos relevantes.
- Identificar campos editados manualmente.
- Validar SKU e descrição.
- Não permitir que a edição de um campo limpe campos não enviados.

### Posições
- Manter endereços físicos e vínculos N:N.
- Permitir visualizar produtos associados a cada endereço.
- Validar rua, nível, posição e capacidade.
- Preservar os parâmetros físicos e não substituir dados ausentes por zero.
- Permitir a visão consolidada por SKU e a visão detalhada por localização.

### Normas
- Manter a flag de norma personalizada e o valor.
- Exibir claramente a norma efetivamente utilizada.
- Distinguir norma de palete de norma de transferência.
- Impedir gravação de norma inválida ou sem unidade coerente.

### Giro / ABC
- Consultar demanda oficial, histórico, métricas e duas classificações ABC.
- Permitir alternar Volume/Valor.
- Identificar produtos sem venda e produtos fora do universo operacional.
- Não misturar o giro legado com a demanda oficial 2026.

---

## 12. Ranking de vendas por categoria

Existe uma frente de evolução para apresentar ranking de vendas agrupado por categoria/grupo. Antes de concluir a implementação:

1. Definir formalmente qual dimensão representa a categoria do ranking: grupo de produto, grupo de faturamento ou outra dimensão.
2. Não confundir grupo de produto com grupo de faturamento.
3. Definir a métrica (volume, valor ou ambas), janela temporal, tratamento de triangulares e deduplicação.
4. Criar/validar a view materializada ou view SQL adequada no Supabase.
5. Integrar o repositório Python e a Fachada.
6. Integrar a interface React.
7. Testar os totais contra consultas independentes no banco.

A view vw_ranking_vendas_categorias foi mencionada no planejamento recente, mas sua existência e definição não foram confirmadas no snapshot de código analisado. Portanto, não deve ser tratada como funcionalidade concluída até validar o objeto no schema public e testar se retorna linhas.

---

## 13. Segurança e autenticação

- Login individual obrigatório antes de abrir a interface.
- Operação online; sem modo offline que permita gravar dados divergentes.
- A chave publishable pode estar no aplicativo, desde que as permissões do banco sejam corretamente limitadas.
- A service_role e qualquer segredo administrativo nunca podem estar no executável, frontend, logs ou repositório.
- Usuários autenticados podem ler apenas o escopo autorizado pela política single-tenant aprovada.
- Escritas passam por RPCs específicas.
- RLS deve estar habilitado nas tabelas expostas.
- RPC SECURITY DEFINER precisa definir search_path seguro, validar argumentos e autorização e ter EXECUTE concedido somente às roles necessárias.
- Revogar permissões padrão de PUBLIC/anon quando não forem necessárias.
- Não confiar em usuário, campos manuais, empresa, estratégia ou lista de campos protegidos informados livremente pelo frontend.
- Tokens de sessão devem ser armazenados com proteção do sistema operacional (DPAPI no Windows) e nunca em texto puro.
- Refresh e logout devem invalidar/atualizar o cliente de forma consistente.
- Erros 401/403 devem levar a mensagem de autenticação/permissão; não tentar contornar com service_role.

### 13.1 Segurança das RPCs

Para cada RPC:
- validar tipo e faixa dos parâmetros;
- validar papel/identidade do chamador;
- validar que o SKU e empresa pertencem ao escopo permitido;
- validar estratégia de importação;
- impedir alteração de campos protegidos por payload adulterado;
- executar transação atômica;
- retornar resultado estruturado e inequívoco;
- evitar expor SQLERRM ou dados internos sensíveis ao usuário final;
- garantir que falhas de auditoria não sejam perdidas no rollback principal.

---

## 14. Histórico, auditoria, backup e limpeza

### Histórico de importações
- Registrar toda tentativa de importação relevante.
- Guardar origem, nome, hash, usuário, datas, estratégia, contagens e estado.
- Guardar motivo de falha.
- Bloquear duplicidade de hash.
- Permitir consultar as últimas execuções.

### Auditoria
Política aprovada:
- registros de importação: permanentes;
- alterações operacionais: retenção de 24 meses;
- logs técnicos: retenção de 90 dias.

O modelo precisa distinguir histórico de importação, auditoria de alterações e logs técnicos. Não usar uma única tabela genérica para finalidades diferentes.

### Backup
- Como Supabase é a fonte operacional única, backup não pode ser apenas cópia de um arquivo SQLite local.
- Disponibilizar exportação/backup consistente dos dados necessários, com data, escopo e validação.
- Backup deve incluir os dados e as relações necessárias para restaurar o sistema.
- Nunca expor credenciais administrativas no cliente.
- Testar restauração, não apenas geração do arquivo.
- A reinstalação/atualização do desktop não deve apagar dados persistidos no Supabase.

### Limpeza
- Operação destrutiva deve exigir confirmação explícita.
- Antes de apagar, executar backup/exportação consistente quando aplicável.
- Registrar usuário, data, escopo e quantidade afetada.
- Preferir operações transacionais e com escopo explícito.
- Não apagar histórico/auditoria permanente por uma ação genérica de “limpar importações”.

---

## 15. Exportações e atualizações

### Exportações
- Permitir exportar relatórios operacionais em XLSX e CSV.
- CSV deve usar UTF-8 com BOM e separador compatível com Excel brasileiro, conforme padrão já adotado.
- Exportação deve respeitar filtros e critérios exibidos na tela.
- O arquivo exportado deve indicar período, métrica e data de geração.

### Atualização do aplicativo
- Verificar manifesto de versão em GitHub Releases ou canal configurado.
- Baixar pacote e validar SHA-256 antes de instalar.
- Criar backup/rollback do executável anterior.
- Trocar arquivos de forma atômica sempre que possível.
- Não alterar ou excluir dados persistidos no Supabase durante atualização.
- Informar versão atual, versão disponível e resultado.

### Instalador Windows
O repositório já contém uma estratégia de empacotamento:
- compilar frontend React;
- empacotar Python/PySide6/QtWebEngine com PyInstaller em modo one-folder;
- gerar instalador por usuário com NSIS;
- criar atalhos e desinstalador;
- manter dados do usuário separados do diretório de instalação.

Comando documentado no repositório:
powershell -ExecutionPolicy Bypass -File scripts\build_instalador.ps1

O instalador deve ser testado em Windows limpo, sem Python ou Node instalados. A desinstalação deve remover o aplicativo, mas não deve apagar dados remotos nem arquivos do usuário sem confirmação clara.

---

## 16. Qualidade, testes e critérios de aceite

### 16.1 Testes obrigatórios

**Domínio**
- fórmulas legadas;
- ABC volume/valor;
- demanda diária;
- desvio padrão amostral;
- dias sem venda e intermitência;
- ES, ROP, estoque-alvo e Q;
- arredondamento final;
- estados zero/sem saldo/negativo;
- elegibilidade de transferência.

**Importação**
- layouts válidos e inválidos;
- números BR/US;
- sentinelas de erro;
- duplicados;
- descrição recuperada;
- campos ausentes;
- campos manuais;
- hash repetido;
- idempotência;
- rollback em erro;
- retorno de falha sem falso sucesso.

**Supabase**
- autenticação e refresh;
- RLS e grants;
- paginação;
- filtros de empresa;
- SKU duplicado em empresas distintas;
- nulos;
- constraints e chaves únicas;
- RPCs autorizadas;
- falha transacional;
- leitura das views e consistência dos totais.

**Interface**
- carregamento e falha de conexão;
- todos os módulos;
- cartões e detalhes;
- tabelas e filtros;
- seletor ABC;
- prévia de importação;
- feedback correto de sucesso/erro;
- exportação.

**Empacotamento**
- instalação limpa;
- execução sem Python/Node;
- login;
- carregamento da UI;
- conexão Supabase;
- importação;
- exportação;
- atualização;
- desinstalação sem perda de dados.

### 16.2 Invariantes de referência registrados

Os seguintes números foram documentados na validação de 14/11/2026 e servem como baseline histórico, não como garantia de que o banco atual ainda contém os mesmos dados:

- Faturamento Supabase: 31.946 linhas após deduplicação de 85 registros exatos.
- Janela 01/08/2026 a 31/10/2026: 91.487 volumes, R$ 12.947.557,41 e 160 SKUs com venda, dos quais 154 ativos.
- ABC operacional ativo: por valor A=43, B=32, C=161; por volume A=44, B=35, C=157.
- Estoque observado: 964 linhas, com 754 saldos nulos, 46 zeros explícitos e 164 positivos.
- Capacidade física do armazém: 648 paletes.

Qualquer mudança nos números precisa ser explicada por alteração de período, dados de origem, deduplicação, status ou regra aprovada. Não ajustar fórmulas apenas para forçar coincidência.

### 16.3 Baseline de testes

A documentação do repositório registra 146 testes aprovados e 1 ignorado em 14/11/2026. Esse resultado não foi reexecutado durante a elaboração deste documento. Toda entrega posterior deve executar a suíte e registrar a saída real.

---

## 17. Auditoria da implementação observada

Esta seção separa o estado encontrado no código do comportamento desejado. Ela deve ser atualizada após cada rodada de correção.

### 17.1 Componentes existentes no repositório

- Aplicação desktop PySide6.
- Frontend React/TypeScript dentro do QtWebEngine.
- Ponte QWebChannel e Fachada.
- Cliente REST/PostgREST e autenticação Supabase.
- Armazenamento de token por DPAPI no Windows.
- Repositórios Supabase para cadastro, estoque, faturamento, posições e normas.
- Agregado DadosOperacionais para carregar os dados.
- Regras de domínio legadas e estatísticas de 2026.
- RPCs de escrita e importação em lote.
- Views de Curva ABC.
- Instalador NSIS e scripts de empacotamento.
- Atualizador com manifesto e validação SHA-256.
- Testes automatizados e fixtures golden.

### 17.2 Divergências e riscos identificados no código

Os itens abaixo foram identificados na inspeção do commit indicado no cabeçalho e precisam ser revalidados antes de declarar a migração concluída:

1. **Importação de estoque:** existe RPC de lote para estoque, mas o fluxo principal de importação analisado não a chama. A RPC de importação completa precisa garantir que o snapshot de estoque seja persistido em estoque_atual.
2. **Giro e carteira:** o payload da importação completa recebe esses dados, mas a RPC analisada apenas percorre/contabiliza os itens. Não os persiste. A carteira confirmada deve ser representada pela reserva do estoque, conforme decisão D3; giro legado não deve alimentar a demanda oficial 2026.
3. **Campos manuais:** a RPC analisada usa a lista _manual_fields enviada no JSON para decidir o que preservar. A decisão de quais campos são manuais deve ser confiável e controlada no servidor.
4. **Grupo de produto:** payload com grupo_produto_id nulo pode sobrescrever o vínculo existente. Campo ausente deve preservar o vínculo, salvo solicitação explícita de remoção.
5. **Normas:** o fluxo observado envia laço e altura zerados ao montar parte do payload de normas. Não pode sobrescrever parâmetros existentes com zeros artificiais.
6. **Erro de RPC:** o retorno ok=false precisa ser convertido em falha no backend. Não retornar resumo inicial com zeros, pois a UI pode anunciar importação concluída.
7. **Atomicidade e histórico:** a estratégia de exceção da RPC precisa garantir rollback dos dados e persistência do registro de falha fora do bloco revertido.
8. **Posições:** a substituição de vínculos SKU-localização deve respeitar se o arquivo é snapshot completo. Não apagar vínculos não presentes em importação parcial.
9. **Empresa do estoque:** o carregamento recebe empresa_estoque, mas a inspeção identificou que o parâmetro não é aplicado ao repositório de estoque. Deve haver filtro explícito para a empresa operacional correta.
10. **Encerramento da aplicação:** o ponto de entrada analisado contém fechamento de variável de conexão SQLite apesar de o fluxo Supabase iniciar sem conexão SQLite. Corrigir o encerramento para não depender de variável inexistente.
11. **Histórico, limpeza e backup:** revisar todos os caminhos antigos que ainda esperam conexão SQLite. A interface não pode oferecer limpeza ou backup que falhe por conn=None.
12. **Inicialização:** falha ao carregar dados Supabase deve bloquear o uso dependente de dados; não abrir a UI como se a carga tivesse ocorrido.
13. **Segurança das RPCs:** revisar GRANT EXECUTE, revogar PUBLIC/anon quando necessário e validar autorização dentro de cada função SECURITY DEFINER.
14. **Views e ranking:** confirmar existência, definição, permissões e dados retornados por cada view. A view de ranking por categoria ainda não está comprovada.
15. **Paridade do frontend:** verificar se todas as páginas e ações estão ligadas ao Supabase e se nenhuma rota continua dependendo de comportamento SQLite.

### 17.3 Regra para declarar uma funcionalidade concluída

Uma funcionalidade só pode ser marcada como concluída quando:
- existe implementação no código;
- a fonte de dados correta está conectada;
- a regra está coberta por teste;
- existe teste de integração ou evidência equivalente para o fluxo crítico;
- a interface apresenta o resultado correto;
- falhas são tratadas sem falso sucesso;
- não existe caminho alternativo que grave dados em fonte obsoleta.

A existência de uma tabela, view, RPC ou tela isolada não comprova que o fluxo ponta a ponta está concluído.

---

## 18. Plano de trabalho recomendado

### P0 — Confiabilidade e segurança
- Corrigir RPCs e fluxo de importação.
- Garantir gravação do estoque atual.
- Corrigir tratamento de falha e atomicidade.
- Proteger campos manuais e vínculos existentes.
- Revisar permissões de SECURITY DEFINER.
- Corrigir filtro de empresa.
- Corrigir inicialização e encerramento.

### P1 — Integridade funcional
- Validar todos os mapeamentos de cadastro, estoque, faturamento, posição e paletização.
- Garantir que nulos não sejam convertidos em zero.
- Garantir que as regras estatísticas estejam aplicadas no fluxo Supabase.
- Garantir consistência da agregação N:N de localizações.
- Validar as telas de Produtos, Posições, Normas e Reposição.

### P2 — Histórico, auditoria e recuperação
- Concluir histórico de importação.
- Implementar auditoria de alterações e retenção.
- Implementar backup/exportação consistente do Supabase.
- Corrigir limpeza destrutiva com escopo e confirmação.
- Testar restauração.

### P3 — Interface e relatórios
- Garantir paridade entre todas as páginas.
- Integrar ranking de vendas por categoria após fechar a definição da dimensão.
- Revisar filtros, ordenação, estados vazios e responsividade.
- Validar exportações.

### P4 — Distribuição
- Gerar instalador NSIS.
- Testar em ambiente limpo.
- Testar atualização e rollback.
- Publicar release somente após os critérios P0–P3 aplicáveis estarem aprovados.

---

## 19. Decisões confirmadas e pendências

### Decisões confirmadas

- Supabase será a fonte operacional única.
- Aplicação permanece desktop Windows com PySide6, QtWebEngine e React.
- Login individual obrigatório e operação online.
- Leitura autenticada conforme modelo single-tenant aprovado.
- Escrita por RPC, sem INSERT/UPDATE/DELETE direto pelo cliente.
- Estoque atual é snapshot; não é necessário manter histórico de snapshots do galpão.
- Faturamento é histórico e alimenta as análises.
- Físico inclui o reservado.
- Faturamento concluído sai da reserva imediatamente.
- Posição operacional = físico − reservado + trânsito.
- Reserva negativa vira zero para o cálculo e gera inconsistência.
- Nulos de estoque representam ausência de saldo, não zero.
- Triangular é booleano e fica fora dos cálculos operacionais.
- Duplicatas exatas de faturamento não entram duas vezes.
- ABC é calculada separadamente por volume e valor.
- ABC operacional considera somente produtos ATIVOS.
- Cortes ABC: 80% e 95%.
- Desvio padrão amostral, com dias sem venda iguais a zero.
- R = 7 dias.
- L = 3 dias.
- Nível de serviço de 95%, z = 1,645.
- Arredondamento para cima somente na quantidade final recomendada.
- Múltiplo de compra padrão = 1.
- Produtos inativos e em racionalização não recebem novas transferências.
- Produtos de exportação ficam separados do estoque doméstico.
- Produtos sem saldo, sem localização ou sem norma válida têm transferência bloqueada.
- Um produto pode possuir várias localizações.
- Grupo de produto e linha são relações cadastrais unitárias por produto.
- Capacidade física: 90 paletes no piso + 558 nas gôndolas = 648.
- Importações precisam preservar edições manuais e registrar histórico.
- Instalador deve ser Windows, com dados independentes do diretório de instalação.

### Pendências que exigem confirmação ou evidência

- Confirmar no schema real que todos os objetos e colunas descritos nas migrations estão instalados.
- Confirmar empresa operacional correta em cada repositório (estoque e faturamento).
- Definir se a janela 2026 permanece fixa ou será parametrizada por trimestre fechado, sem misturar períodos.
- Confirmar a origem oficial e o ciclo de atualização de em_transito.
- Confirmar o processo de confirmação/baixa de recomendações e o histórico de reposições.
- Definir a dimensão usada no ranking por categoria: grupo de produto ou grupo de faturamento.
- Confirmar a view vw_ranking_vendas_categorias e seu SQL.
- Validar política de sessão, expiração e troca de senha.
- Definir formato e processo de backup/restauração Supabase.
- Validar política de auditoria de alterações e retenção em produção.
- Reconciliar os dados atuais com os backups criados durante a migração.

---

## 20. Glossário

| Termo | Significado |
|---|---|
| SKU | Código único do produto |
| Físico | Quantidade total presente no galpão, incluindo reservas |
| Reservado | Quantidade comprometida em pedidos confirmados |
| Em trânsito | Quantidade a caminho do armazém |
| Disponível | Saldo derivado após considerar reservas |
| IP | Posição de estoque: físico − reservado + trânsito |
| ES | Estoque de segurança |
| ROP | Ponto de ressuprimento |
| S | Estoque-alvo |
| Q | Necessidade líquida de reposição |
| L | Lead time |
| R | Período de revisão/cobertura |
| ADI | Intervalo médio entre dias com demanda |
| CV | Coeficiente de variação |
| ABC | Classificação de relevância acumulada por volume ou valor |
| Triangular | Operação identificada como triangular e excluída dos cálculos operacionais |
| Vintage | Data/hora de emissão do extrato de origem |
| RPC | Função PostgreSQL chamada remotamente para executar operação controlada |
| RLS | Row Level Security, política de acesso por linha no PostgreSQL |

---

## 21. Documentos relacionados e precedência

Este documento deve ser usado como referência funcional central. Os demais documentos continuam úteis para detalhes específicos:

- README.md — visão rápida, instalação e comandos.
- docs/MANUAL_USO.md — instruções para o operador.
- docs/DOCUMENTACAO_TECNICA.md — detalhes históricos de implementação e testes.
- docs/MIGRACAO_SUPABASE.md — histórico de decisões, schema, migrações e validações.
- docs/padrao_insercao_importacao_dados.pdf — padrão de inserção e importação.

Se houver conflito entre a descrição histórica dos documentos antigos e as regras aprovadas nesta especificação, registrar a divergência e atualizar os documentos antigos. Não alterar silenciosamente uma regra de negócio aprovada.
