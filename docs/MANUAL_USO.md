# Manual de Uso - Gestão de Estoque

## Objetivo
Este aplicativo converte a planilha Excel existente em um sistema de gestão de estoque funcional para desktop (Windows), com reposição, posições, normas, giro/ABC e exportações, sem executar macros VBA.

## Requisitos
- Windows 10/11
- Python 3.12 instalado (para execução em modo script) OU o executável gerado pelo PyInstaller
- Permissões para criar pastas em `%LOCALAPPDATA%\EstoqueDesktop\`

## Instalação (modo script)
1. Descompacte o pacote em `C:\EstoqueDesktop\` ou no local desejado.
2. Abra um terminal na pasta e execute:
   ```cmd
   pip install -r requirements.txt
   INICIAR_WINDOWS.bat
   ```

## Primeiro uso
- Na primeira execução, o aplicativo procura automaticamente a planilha original
  (`PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL _Original.xlsm`) para semear o banco. Caso não a encontre, vá em **Importação > Escolher arquivo** e selecione o arquivo `.xlsm`/`.xlsx`/`.xls`.
- O banco fica em: `%LOCALAPPDATA%\EstoqueDesktop\estoque.db`
- Backups ficam em: `%LOCALAPPDATA%\EstoqueDesktop\backups\`
- Exportações: `%LOCALAPPDATA%\EstoqueDesktop\exportacoes\`

## Telas
- **Painel:** barra lateral retrátil (botão ☰ no topo) e **12 indicadores** — cada cartão mostra **um único dado** (Ocupação atual, Ocupação projetada, Paletes ocupados, Paletes disponíveis, Venda média/mês, Estoque excedente, Disponibilidade negativa, Ocupação física, Itens com déficit, Compra recomendada, Mais vendido (média/mês) e Menos vendido (média/mês)). A contagem de produtos ativos (cadastrados que entram nas contas) aparece como número compacto na faixa de última atualização. Todos os cartões são clicáveis e abrem uma **janela dedicada** com o valor, os critérios do cálculo e a tabela dos registros reais (com pesquisa, ordenação e filtro); passar o mouse mostra um balão explicativo. Traz também o gráfico **ABC** (clicar em A/B/C abre um painel interno só com os nomes dos produtos da categoria), o **top 10 de vendas** (passe o mouse na barra para ver o nome completo do produto e a quantidade vendida) e o histórico de importações
- **Produtos:** CRUD com marcação de "edição manual" (preservada ao reimportar)
- **Importação:** análise prévia + escolha de estratégia de conflito (transacional)
- **Reposição:** linhas calculadas conforme regras validadas + exportação + filtro instantâneo
- **Normas:** uso de norma personalizada x padrão + filtro instantâneo
- **Posições/Capacidade:** consolidados atual e projetado + filtro instantâneo
- **Giro/ABC:** classificação ABC dupla com seletor entre **Volume** (padrão operacional) e **Valor (R$)**, limites A ≤ 80%, B ≤ 95% e C > 95% + filtro instantâneo

## Demanda Oficial 2026, Curva ABC (Volume/Valor) e Cálculo Estatístico de Reposição
- O sistema utiliza **exclusivamente os dados atuais de 2026** (`Faturamento 2026.xlsx` e `Cadastro Produtos.xlsx`) para todos os cálculos operacionais, isolando o histórico de anos anteriores.
- **Período estatístico**: últimos 3 meses completos (`01/08/2026` a `31/10/2026`, 92 dias), descontando automaticamente duplicidades exatas e operações triangulares (preservadas no banco para auditoria).
- **Seletor Volume vs. Valor**: no Painel, em Giro/ABC e em Reposição, alterne entre **Volume** (quantidade física vendida — padrão para transferências) e **Valor (R$)** (faturamento financeiro). Os indicadores físicos do armazém (Paletes ocupados, Paletes disponíveis, Ocupação física, Ocupação atual e Ocupação projetada) permanecem inalterados ao trocar o critério.
- **Parâmetros estatísticos**: Lead time confirmado de **3 dias**, nível de serviço de **95%** ($z = 1{,}645$), estoque de segurança $ES = z \cdot \sigma \cdot \sqrt{L}$ e ponto de ressuprimento $ROP = \bar{d} \cdot L + ES$ (considerando os dias sem venda no desvio padrão diário).
- **Situações de estoque**:
  - **Estoque zero**: saldo informado explicitamente como `0`; participa normalmente de ruptura, ROP e sugestão de transferência quando houver demanda.
  - **Sem saldo informado**: célula vazia na origem (dado ausente); exibido como `"Sem saldo"` e bloqueado para geração automática de transferência até que o saldo real seja informado.
  - **Estoque / Disponibilidade negativa**: preservado com sinal negativo e destacado com alerta para investigação.
  - **Produtos sem posição, inativos, em racionalização ou exportação**: produtos ativos sem posição aparecem nos relatórios com alerta `"Sem localização"` (sem transferência calculada até o endereçamento); produtos inativos, em racionalização ou de exportação não geram novas transferências domésticas.
- **Relatórios/Backup:** exportações diversas e backup/restauração
- **Atualizações:** verificação de novas versões, configuração do canal (`manifest.json` via URL ou pasta de rede), download validado por SHA-256 e instalação com backup automático prévio do banco

## Capacidade e ocupação (não confundir)
O painel separa **duas** medidas de capacidade:
- **Capacidade física do armazém** (em paletes): **648** paletes = **90** no piso (chão) + **558** nas gôndolas. Os cartões **Paletes ocupados** (soma dos paletes usados pelas posições), **Paletes disponíveis** (648 − ocupado) e **Ocupação física** (ocupado ÷ 648) usam essa base.
- **Capacidade das posições** (métrica da planilha, em unidades de produto: capacidade + norma×3): base dos cartões **Ocupação atual** e **Ocupação projetada**. É um número diferente e serve a outra finalidade.

## Importação da planilha
- **Nunca** executa macros. Lê valores via `openpyxl` (data_only).
- Estratégias:
  - *Preservar edições manuais* (recomendado): mantém campos marcados manualmente
  - *Sobrescrever tudo*: substitui valores pela planilha
  - *Manter existentes*: só importa novos produtos
- É transacional: se ocorrer erro, nada é gravado.
- **Regras de leitura (iguais às da inserção manual):**
  - **Código** e **descrição** são obrigatórios. Linha sem código é ignorada;
    linha sem descrição em nenhuma aba é **inválida** e não é importada.
  - **Código repetido**: vale apenas a **primeira** ocorrência (as demais vão para "duplicados").
  - Descrição ausente na Entrada pode ser recuperada nas abas auxiliares
    (prioridade: Carteira < Controle < Norma < Giro < Plan1).
  - Campos numéricos vazios viram **0**; valor unitário/cubagem vazios ficam **não informados**.
  - Sentinelas de erro do Excel (`#N/A`, `#REF!`, `#DIV/0!`…) são tratadas como **vazio**.
  - Números são aceitos em BR e US (`1.234,56` ou `1234,56`).
- O documento completo do padrão de dados está em
  [`docs/padrao_insercao_importacao_dados.pdf`](padrao_insercao_importacao_dados.pdf).

## Importação do estoque virtual Sankhya
- Na tela **Importação**, escolha o arquivo exportado do Sankhya (`.xls`, `.xlsx` ou `.csv`).
  O formato é detectado automaticamente (cabeçalho com `CODPROD` + `DESCRPROD`).
- Mapeamento: `CODPROD`→código, `DESCRPROD`→descrição, `CODEMP`→empresa,
  coluna de quantidade→estoque, `RESERVADO`→reservado, `FATURADO`→faturado
  (quantidade vendida no período), `CODVOL`→unidade.
- Linhas do mesmo produto (várias empresas/locais) são **somadas**.
- Linhas cuja `SITUACAO` indica que o estoque não pertence à empresa são ignoradas
  (aparecem nos avisos da prévia).
- Vale a mesma prévia + estratégias de conflito da planilha padrão.

## Regras aplicadas
- Estão refletidas em `src/gestao_estoque/domain/rules.py` e validadas por testes com 2.932 comparações contra a planilha.
- Quando a coluna **T (Estoque de segurança)** foi digitada manualmente na planilha (sem fórmula), o valor fixo é respeitado.
- Produtos referenciados somente em abas auxiliares (Controle/Giro/Norma/Carteira/Plan1) são criados automaticamente com descrição mínima para não quebrar totais.

## Estoque vazio (produtos fora das contas)
Célula de estoque **vazia** na planilha ou no relatório do ERP significa que o
produto **não está no galpão** — não é o mesmo que estoque zero (zero explícito
segue contando normalmente).
- Produto **sem saldo e sem venda** registrada: fica **fora das contas** — não
  entra na contagem dos indicadores (Produtos cadastrados, com estoque,
  excedentes, etc.) nem na lista de Reposição. Continua salvo no banco e pode
  ser consultado na tela de Produtos.
- Produto **sem saldo mas com venda** registrada: é mantido, com estoque zerado
  (é ele que alimenta a sugestão de reposição).
- A prévia da importação avisa quantos produtos vieram sem saldo e quantos
  ficarão fora das contas.
- Informar o estoque à mão (tela de Produtos) faz o produto voltar a contar.

## Dados do ERP (vintage do extrato)
Os relatórios do Sankhya trazem no cabeçalho a data/hora em que foram
gerados (`Emissão:20/10/2026 11:42:16`). O aplicativo guarda essa data:
- **Importação > Prévia**: mostra o campo **Emitido em**;
- **Importação > Histórico**: a coluna **Emitido em** mostra a data de cada
  importação (vazia para a planilha padrão);
- **Painel**: a faixa de atualização informa "extrato de 20/10/2026 às 11:39".
- Se você importar um relatório **mais antigo** que o extrato já carregado, a
  prévia avisa: *"este relatório foi emitido em …, mas os dados atuais são de
  …; importar substitui os dados mais novos por dados mais antigos"*.
  A importação **não é bloqueada** — a decisão é sua.

## Backup
- Use **Relatórios/Backup > Criar backup do banco** ou copie `estoque.db` manualmente.
- Restauração: copie um `.db` de backup para substituir o atual (faça um backup prévio).
- **Apagar todas as importações**: na tela **Importação**, seção “Zona de perigo”.
  Remove produtos, posições, normas, giro, carteira e histórico de importações
  (mantém reposições registradas e logs), sempre com **backup automático** prévio
  e confirmação dupla.

## Geração de executável (PyInstaller)
```cmd
pip install pyinstaller
pyinstaller estoque.spec
```
O resultado fica em `dist\GestaoEstoque\GestaoEstoque.exe`. O `.exe` usa o mesmo diretório persistente de dados, não apagando dados ao atualizar.

## Dicas
- Use o botão **Calcular/Atualizar** em Reposição após editar produtos/posições/normas.
- Exportações aceitam `.xlsx` ou `.csv` (separador `;` para melhor compatibilidade com Excel PT-BR).
- Todas as operações críticas usam transações SQLite.
