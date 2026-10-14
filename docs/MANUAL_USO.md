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
- Na primeira execução, o aplicativo procura automaticamente a planilha com endereçamento
  (`PLANILHA ATUALIZADA - COM ENDERECAMENTO.xlsm`) para semear o banco, com fallback para a
  planilha original. Caso não a encontre, vá em **Importação > Escolher arquivo** e selecione o arquivo `.xlsm`/`.xlsx`/`.xls`.
- O banco fica em: `%LOCALAPPDATA%\EstoqueDesktop\estoque.db`
- Backups ficam em: `%LOCALAPPDATA%\EstoqueDesktop\backups\`
- Exportações: `%LOCALAPPDATA%\EstoqueDesktop\exportacoes\`

## Telas
- **Painel:** KPIs clicáveis (abrem a lista dos produtos/posições de cada indicador; passar o mouse mostra um balão explicando o indicador), ABC, top 10 giro, alertas e histórico de importações
- **Produtos:** CRUD com marcação de "edição manual" (preservada ao reimportar)
- **Importação:** análise prévia + escolha de estratégia de conflito (transacional)
- **Reposição:** linhas calculadas conforme regras validadas + exportação + filtro instantâneo
- **Normas:** uso de norma personalizada x padrão + filtro instantâneo
- **Posições/Capacidade:** consolidados atual e projetado + filtro instantâneo
- **Giro/ABC:** classificação por venda média/mês + filtro instantâneo
- **Relatórios/Backup:** exportações diversas e backup/restauração

## Importação da planilha
- **Nunca** executa macros. Lê valores via `openpyxl` (data_only).
- Estratégias:
  - *Preservar edições manuais* (recomendado): mantém campos marcados manualmente
  - *Sobrescrever tudo*: substitui valores pela planilha
  - *Manter existentes*: só importa novos produtos
- É transacional: se ocorrer erro, nada é gravado.

## Importação do estoque virtual Sankhya
- Na tela **Importação**, escolha o arquivo exportado do Sankhya (`.xls`, `.xlsx` ou `.csv`).
  O formato é detectado automaticamente (cabeçalho com `CODPROD` + `DESCRPROD`).
- Mapeamento: `CODPROD`→código, `DESCRPROD`→descrição, `CODEMP`→empresa,
  coluna de quantidade→estoque, `RESERVADO`→reservado, `CODVOL`→unidade.
- Linhas do mesmo produto (várias empresas/locais) são **somadas**.
- Linhas cuja `SITUACAO` indica que o estoque não pertence à empresa são ignoradas
  (aparecem nos avisos da prévia).
- Vale a mesma prévia + estratégias de conflito da planilha padrão.

## Regras aplicadas
- Estão refletidas em `src/gestao_estoque/domain/rules.py` e validadas por testes com 2.932 comparações contra a planilha.
- Quando a coluna **T (Estoque de segurança)** foi digitada manualmente na planilha (sem fórmula), o valor fixo é respeitado.
- Produtos referenciados somente em abas auxiliares (Controle/Giro/Norma/Carteira/Plan1) são criados automaticamente com descrição mínima para não quebrar totais.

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
