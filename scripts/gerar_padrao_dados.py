"""Gera o PDF normativo de inserção/importação de dados.

O documento descreve o padrão **oficial** aceito pelo aplicativo: estrutura da
planilha padrão, formatos aceitos, regras de validação/tratamento de vazios,
duplicidades/inválidos e as diferenças entre importar e inserir manualmente.

Todo o conteúdo abaixo é derivado do comportamento real do sistema
(``importers/excel_reader.py``, ``importers/sankhya_reader.py``,
``importers/numeros.py``, ``services/import_service.py`` e a tela de cadastro
manual ``ui/pages/produtos.py``). Não há regras inventadas: o que é ambíguo é
explicitado na seção final.

Uso::

    python scripts/gerar_padrao_dados.py

Gera ``docs/padrao_insercao_importacao_dados.pdf``.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO_PADRAO = RAIZ / "docs" / "padrao_insercao_importacao_dados.pdf"

# Paleta da marca (espelha ui/tema.py) para o PDF seguir a identidade visual.
MARCA = "#ED9420"
MARCA_ESCURA = "#C8781A"
MARCA_AMBAR = "#F2BD2E"
MARCA_CLARA = "#FDF2E2"
GRAFITE = "#2B2521"
VERDE = "#2E9E6B"
VERMELHO = "#D64541"
CINZA_BORDA = "#E6D9C6"


# ---------------------------------------------------------------------------
# Tabelas de colunas (fonte: importers/excel_reader.py)
# Colunas 1-based conforme lidas pelo sistema.
# ---------------------------------------------------------------------------

ABAS = [
    ("Entrada de Produtos", "Sim", 3, "'Cód. Prod.' na coluna C", [
        ("A", "Cód. Emp.", "texto", "opcional", "Não é lida/importada."),
        ("B", "Empresa", "texto", "opcional", "Preenchida no produto (ex.: 4)."),
        ("C", "Cód. Prod.", "texto/número", "obrigatória",
         "Identifica a linha. Vazia => linha ignorada."),
        ("D", "Produto (descrição)", "texto", "obrigatória*",
         "Obrigatória após recuperação nas abas auxiliares."),
        ("E", "Estoque", "número", "opcional", "Vazio/erro => 0."),
        ("F", "ESTQFABALMGAL", "número", "opcional", "Vazio/erro => 0."),
        ("G", "RESERVADO_OC", "número", "opcional", "Vazio/erro => 0."),
        ("H", "RESERVADO", "número", "opcional", "Vazio/erro => 0."),
        ("I", "Produzir", "número", "opcional", "Vazio/erro => 0."),
        ("J", "Disponível", "número", "opcional",
         "Estoque virtual. Vazio/erro => 0."),
        ("K", "FATURADO", "número", "opcional",
         "Venda/mês. Também é fallback do Giro."),
        ("L", "RESERVFABALMGAL", "número", "opcional", "Vazio/erro => 0."),
    ]),
    ("Controle de Reposição", "Recomendada", 1, "'Código Produto' na coluna A", [
        ("A", "Código Produto", "texto/número", "obrigatória",
         "Identifica a linha. Vazia => linha ignorada."),
        ("B", "Descrição", "texto", "opcional",
         "Se vazia, usa a descrição da Entrada."),
        ("C", "Und", "texto", "opcional", "Unidade (ex.: UN, CX)."),
        ("D", "Rua", "inteiro", "opcional", "Convertido para inteiro."),
        ("E", "Nível", "inteiro", "opcional", "Convertido para inteiro."),
        ("F", "Posição", "inteiro", "opcional", "Convertido para inteiro."),
        ("G", "Capacidade", "número", "opcional", "Vazio/erro => 0."),
        ("H", "Laço", "número", "opcional", "Vazio/erro => 0."),
        ("I", "Altura", "número", "opcional", "Vazio/erro => 0."),
        ("T", "Estoque segurança (manual)", "número", "opcional",
         "Só é lido quando a célula NÃO é fórmula (digitação manual)."),
        ("Y", "Confirmação pedido/pallet", "número", "opcional", "Vazio/erro => 0."),
    ]),
    ("Norma para Transferência", "Recomendada", 1, "'Código Produto' na coluna A", [
        ("A", "Código Produto", "texto/número", "obrigatória", "Identifica a linha."),
        ("B", "Descrição", "texto", "opcional", "Uso apenas informativo/fallback."),
        ("G", "Norma personalizada", "número", "opcional", "Vazio => sem norma."),
        ("H", "Usar", "texto", "opcional",
         "Considerado SIM quando começa com 'SIM' (ex.: 'SIM', 'SIM - ...')."),
    ]),
    ("Giro", "Recomendada", 1, "'Código Produto' na coluna A", [
        ("A", "Código Produto", "texto/número", "obrigatória", "Identifica a linha."),
        ("B", "Descrição", "texto", "opcional",
         "Se vazia, usa a descrição da Entrada."),
        ("C", "Dias de estoque", "número", "opcional", "Vazio/erro => 0."),
        ("E", "Venda média/mês", "número", "opcional",
         "Se vazio, usa o FATURADO da Entrada."),
    ]),
    ("Carteira", "Recomendada", 2, "'Código Produto' na coluna A", [
        ("A", "Código Produto", "texto/número", "obrigatória", "Identifica a linha."),
        ("B", "Descrição", "texto", "opcional", "Uso informativo."),
        ("C", "Valor", "número/moeda", "opcional", "Vazio/erro => 0."),
    ]),
    ("Plan1", "Opcional", 3, "'Código Produto' na coluna A", [
        ("A", "Código Produto", "texto/número", "obrigatória", "Identifica a linha."),
        ("B", "Descrição", "texto", "opcional", "Uso informativo/fallback."),
        ("X", "Valor unitário", "número/moeda", "opcional",
         "Vazio => não informado (None)."),
        ("Y", "Cubagem unitária", "número", "opcional",
         "Vazio => não informado (None)."),
    ]),
]


def _linha_col(c: tuple) -> str:
    col, nome, tipo, obrig, obs = c
    cor = VERMELHO if obrig.startswith("obrigat") else GRAFITE
    return (
        f'<tr><td align="center"><b>{col}</b></td><td>{nome}</td>'
        f'<td align="center">{tipo}</td>'
        f'<td align="center"><font color="{cor}">{obrig}</font></td>'
        f'<td>{obs}</td></tr>'
    )


def _tabela_abas() -> str:
    partes = []
    for nome, importa, linha_cab, onde_cab, cols in ABAS:
        partes.append(
            f'<h3>Aba &quot;{nome}&quot; &nbsp;<font size="2" color="{MARCA_ESCURA}">'
            f'({importa} · cabeçalho na linha {linha_cab}: {onde_cab})</font></h3>'
            f'<table border="1" cellspacing="0" cellpadding="4" width="100%">'
            f'<tr bgcolor="{MARCA_CLARA}">'
            f'<th>C</th><th>Coluna</th><th>Tipo</th><th>Obrigat.</th>'
            f'<th>Observações</th></tr>'
            + "".join(_linha_col(c) for c in cols)
            + '</table>'
        )
    return "".join(partes)


def montar_html() -> str:
    from datetime import datetime
    hoje = datetime.now().strftime("%d/%m/%Y")
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body {{ font-family: "Segoe UI", Arial, sans-serif; color: {GRAFITE}; font-size: 9.5pt; }}
h1 {{ color: {MARCA_ESCURA}; font-size: 19pt; margin: 0 0 2px 0; }}
h2 {{ color: {MARCA}; font-size: 13pt; margin: 16px 0 6px 0; }}
h3 {{ color: {MARCA_ESCURA}; font-size: 10.5pt; margin: 12px 0 4px 0; }}
p  {{ margin: 4px 0; }}
ul {{ margin: 4px 0 4px 16px; }}
li {{ margin: 2px 0; }}
table {{ margin: 4px 0 8px 0; }}
th {{ color: {MARCA_ESCURA}; font-size: 8.5pt; }}
td {{ font-size: 8.5pt; }}
code {{ font-family: "Consolas", "Courier New", monospace;
        background-color: {MARCA_CLARA}; }}
.sub {{ color: #6E655C; font-size: 10pt; }}
.box {{ background-color: {MARCA_CLARA}; border: 1px solid {MARCA_AMBAR};
        padding: 8px 10px; margin: 8px 0; }}
.ok {{ color: {VERDE}; font-weight: bold; }}
.err {{ color: {VERMELHO}; font-weight: bold; }}
.warn {{ color: {MARCA_ESCURA}; font-weight: bold; }}
</style></head><body>

<h1>Padrão Oficial de Inserção e Importação de Dados</h1>
<p class="sub">Gestão de Estoque Desktop &nbsp;·&nbsp; documento normativo de dados
&nbsp;·&nbsp; emitido em {hoje}</p>

<div class="box">
<b>Resumo.</b> O aplicativo aceita dados por três caminhos: (1) importação da
<b>planilha padrão Excel</b> (.xlsx/.xlsm), (2) importação do <b>estoque virtual
Sankhya</b> (.xls/.xlsx/.csv) e (3) <b>inserção manual</b> na tela de Produtos.
Este documento define as colunas, tipos, formatos e validações de cada caminho e
explicita o que é idêntico e o que difere entre eles.
</div>

<div class="box">
<b>Capacidade física do armazém (referência operacional).</b> Piso (chão):
<b>90 paletes</b>; gôndolas: <b>558 paletes</b>; total: <b>648 paletes</b>. Este valor é
informado pela operação e <b>não</b> deriva da planilha. No aplicativo ele alimenta os
indicadores físicos (<i>Capacidade física</i>, <i>Paletes ocupados</i>, <i>Paletes
disponíveis</i> e <i>Ocupação física</i>), que são <b>separados</b> da "capacidade das
posições" (<code>Controle!P = Capacidade + Norma×3</code>, em unidades de produto).
</div>

<h2>1. Objetivo e escopo</h2>
<p>Estabelecer o padrão único de entrada de dados de estoque, de forma que o
mesmo dado produza o mesmo resultado, seja digitado à mão ou importado de uma
planilha. O documento cobre a estrutura e a obrigatoriedade das colunas, os
formatos aceitos, as regras de validação e de tratamento de células vazias,
duplicadas ou inválidas, além de exemplos e de orientações práticas.</p>

<h2>2. Formatos e fluxos aceitos</h2>
<table border="1" cellspacing="0" cellpadding="4" width="100%">
<tr bgcolor="{MARCA_CLARA}"><th>Fluxo</th><th>Extensões</th><th>Detecção</th>
<th>Observação</th></tr>
<tr><td>Planilha padrão Excel</td><td>.xlsx, .xlsm</td>
<td>Presença da aba <i>Entrada de Produtos</i></td>
<td>Macros VBA nunca são executadas; lê-se apenas os valores.</td></tr>
<tr><td>Estoque virtual Sankhya</td><td>.xls, .xlsx, .csv</td>
<td>Âncoras <code>CODPROD</code> + <code>DESCRPROD</code></td>
<td>.csv e .xls usam sempre este fluxo.</td></tr>
<tr><td>Inserção manual</td><td>—</td><td>Tela <i>Produtos</i></td>
<td>Um produto por vez, com validação de código e descrição.</td></tr>
</table>
<p>Para arquivos <code>.xlsx/.xlsm</code> que <b>não</b> têm a aba
<i>Entrada de Produtos</i>, o sistema procura as âncoras do Sankhya e, se
achá-las, trata o arquivo como estoque virtual.</p>

<h2>3. Planilha padrão (Excel) — estrutura</h2>
<h3>3.1 Detecção do cabeçalho</h3>
<p>O sistema não exige uma posição fixa de linha. Em cada aba, procura o rótulo
de cabeçalho nas primeiras <b>12 linhas</b>:</p>
<ul>
<li><i>Entrada de Produtos</i>: rótulo <code>Cód. Prod.</code> na coluna <b>C</b>.</li>
<li>Demais abas: rótulo <code>Código Produto</code> na coluna <b>A</b>.</li>
</ul>
<p>Assim, linhas de título/emissão (por exemplo
<code>Emissão:31/03/2022 17:02:53</code>) antes do cabeçalho são ignoradas com
segurança. A única aba <b>obrigatória</b> é <i>Entrada de Produtos</i>; abas
ausentes são simplesmente não importadas.</p>

{_tabela_abas()}

<p><b>*</b> Na <i>Entrada</i>, a descrição pode estar vazia na própria linha
desde que exista em uma aba auxiliar (fallback); caso contrário, a linha é
considerada <b>inválida</b> e não é importada (ver seção 7).</p>

<h2>4. Estoque virtual Sankhya</h2>
<p>O relatório do Sankhya não tem layout fixo: as colunas são identificadas por
<b>apelidos</b> (maiúsculas, sem acento e sem espaços/underscore). As duas
âncoras obrigatórias são:</p>
<ul>
<li><code>CODPROD</code> (ou <code>CODPRODUTO</code>, <code>CODIGO</code>…) → código;</li>
<li><code>DESCRPROD</code> (ou <code>DESCRICAO</code>, <code>PRODUTO</code>…) → descrição.</li>
</ul>
<p>Colunas reconhecidas (opcionais): <code>CODEMP</code> (empresa),
<code>ESTOQUE</code>/<code>SALDO</code> (quantidade), <code>RESERVADO</code>,
<code>ESTOQUE VIRTUAL</code>/<code>DISPONIVEL</code>, <code>CODVOL</code>
(unidade) e <code>SITUACAO</code>.</p>
<ul>
<li>Linhas do <b>mesmo produto</b> (empresas/locais/parceiros distintos) são
<b>somadas</b> em um único registro.</li>
<li>Linhas cuja <code>SITUACAO</code> indica que o estoque <b>não pertence à
empresa</b> são ignoradas (e contadas em avisos).</li>
<li>A descrição é obrigatória (mesma regra da Entrada): linha sem descrição não
cria produto.</li>
<li>Coluna ausente = campo não é tocado (permanece o que já existir no produto).</li>
</ul>

<h2>5. Formatos aceitos — números, textos e datas</h2>
<h3>5.1 Números</h3>
<p>Valores numéricos são lidos em <b>formato brasileiro ou americano</b>:</p>
<table border="1" cellspacing="0" cellpadding="4" width="100%">
<tr bgcolor="{MARCA_CLARA}"><th>Entrada na célula</th><th>Interpretação</th>
<th>Justificativa</th></tr>
<tr><td>célula numérica (5, 5.5)</td><td>o próprio valor</td><td>tipo já numérico</td></tr>
<tr><td><code>1.234,56</code></td><td>1234,56</td>
<td>ponto = milhar, vírgula = decimal (BR)</td></tr>
<tr><td><code>2,5</code></td><td>2,5</td><td>vírgula decimal (BR)</td></tr>
<tr><td><code>2.5</code></td><td>2,5</td><td>ponto decimal (US)</td></tr>
<tr><td><code>0,00 UN</code></td><td>0</td>
<td>o sufixo (unidade) é ignorado</td></tr>
<tr><td>célula vazia / <code>#N/A</code> / <code>#REF!</code>…</td>
<td>tratado como vazio</td><td>sentinelas de erro do Excel</td></tr>
<tr><td><code>abc</code> (sem dígitos)</td><td>vazio</td><td>texto não numérico</td></tr>
</table>
<p>Em campos obrigatórios de aspecto numérico, "vazio" vira <b>0</b>; em campos
opcionais (valor unitário, cubagem, norma personalizada), "vazio" permanece
<b>não informado</b>.</p>

<h3>5.2 Textos</h3>
<ul>
<li>Espaços no início/fim são removidos.</li>
<li>Sentinelas de erro de fórmula do Excel — <code>#N/A</code>, <code>#REF!</code>,
<code>#DIV/0!</code>, <code>#VALUE!</code>, <code>#NAME?</code>, <code>#NULL!</code>,
<code>#NUM!</code>, <code>#GETTING_DATA</code>, <code>#SPILL!</code>,
<code>#CALC!</code> — são tratadas como <b>texto vazio</b> (nunca como conteúdo).</li>
<li>O código do produto com valor <code>1234.0</code> é normalizado para
<code>1234</code> (remove o <code>.0</code> de floats).</li>
</ul>

<h3>5.3 Datas</h3>
<p>O sistema <b>não interpreta datas como dado de negócio</b>: o padrão de
entrada é numérico/textual. Datas aparecem apenas em linhas de título/emissão
(ex.: <code>Emissão:31/03/2022 17:02:53</code>), que ficam acima do cabeçalho e
são ignoradas. Não há campo de data obrigatório em nenhuma aba.</p>
<div class="box"><b>Ambiguidade declarada.</b> A cadeia <code>1,234.56</code>
(com vírgula e ponto) é interpretada pela convenção <b>brasileira</b>
(vírgula = decimal), resultando em 1,23456. Para evitar dúvida, prefira
<code>1.234,56</code> (BR) ou um valor já numérico na célula.</div>

<h2>6. Regras de preenchimento, validação e tratamento de vazios</h2>
<ul>
<li><b>Código</b> é a chave. Linha sem código é ignorada (silenciosamente se a
linha estiver totalmente vazia; contada em avisos caso tenha outros dados).</li>
<li><b>Descrição</b> é obrigatória para criar/importar um produto. Se estiver
vazia na aba de origem, o sistema tenta recuperá-la nas abas auxiliares, nesta
<b>ordem de prioridade</b> (a última não vazia prevalece):
Carteira &lt; Controle de Reposição &lt; Norma &lt; Giro &lt; Plan1.</li>
<li><b>Campos vazios em geral</b> viram <code>0</code> (numéricos) ou string
vazia (textos). Campos opcionais de precisão (valor unitário e cubagem) ficam
<b>não informados</b> quando vazios.</li>
<li><b>Dias de estoque / venda média</b>: se a venda média do Giro estiver
vazia, usa-se o <b>FATURADO</b> da Entrada como fallback.</li>
<li><b>Estoque de segurança (Controle, coluna T)</b> só é lido como override
manual quando a célula <b>não é fórmula</b>; se for fórmula, o valor calculado
pela planilha é preservado pela lógica da aplicação.</li>
<li><b>Norma</b>: "usar personalizada" é considerado SIM quando a célula
começa com <code>SIM</code> (aceita variações como <code>SIM - ...</code>).</li>
</ul>

<h2>7. Duplicidades, inválidos e inconsistências</h2>
<table border="1" cellspacing="0" cellpadding="4" width="100%">
<tr bgcolor="{MARCA_CLARA}"><th>Situação</th><th>Tratamento</th><th>Efeito na prévia</th></tr>
<tr><td><b class="warn">Código duplicado</b> na Entrada</td>
<td>A <b>primeira ocorrência vence</b>; as demais são descartadas.</td>
<td>Contadas em "duplicados".</td></tr>
<tr><td><b class="err">Linha sem descrição</b> em nenhuma aba</td>
<td>Não é importada (descrição é obrigatória).</td>
<td>Contada em "inválidos".</td></tr>
<tr><td><b class="ok">Produto só em aba auxiliar</b> (com descrição)</td>
<td>É criado como cadastro mínimo, para não perder posição/giro/norma/carteira.</td>
<td>Contado em "novos"/"existentes".</td></tr>
<tr><td><b>Sentinela de erro</b> (<code>#N/A</code>…) como descrição</td>
<td>Tratada como descrição vazia → linha inválida se não houver fallback.</td>
<td>Contada em "inválidos" quando aplicável.</td></tr>
</table>
<p><b>Importante:</b> a prévia (tela de importação) e a aplicação real usam
exatamente as mesmas regras, portanto os números apresentados coincidem com o
resultado efetivo da importação.</p>

<h2>8. Exemplos válidos e inválidos</h2>
<h3>8.1 Entrada de Produtos</h3>
<table border="1" cellspacing="0" cellpadding="4" width="100%">
<tr bgcolor="{MARCA_CLARA}"><th>Cód. Prod.</th><th>Produto</th><th>Estoque</th>
<th>Resultado</th><th>Motivo</th></tr>
<tr><td>1001</td><td>MONITOR 23.8</td><td>10</td>
<td class="ok">Importado</td><td>código e descrição válidos</td></tr>
<tr><td>1002</td><td>2,5</td><td>—</td>
<td class="ok">Importado</td><td>"2,5" na descrição é texto (não número)</td></tr>
<tr><td>1003</td><td><i>(vazio)</i></td><td>5</td>
<td class="warn">Recupera descrição</td>
<td>descrição vem de aba auxiliar, se existir</td></tr>
<tr><td>1004</td><td><i>(vazio)</i></td><td>5</td>
<td class="err">Inválido</td><td>sem descrição em nenhuma aba</td></tr>
<tr><td>1001</td><td>DUPLICADO</td><td>99</td>
<td class="warn">Descartado</td><td>código já lido antes (primeira vence)</td></tr>
<tr><td><code>#N/A</code></td><td>—</td><td>—</td>
<td>Ignorado</td><td>linha sem código</td></tr>
</table>

<h3>8.2 Números (formato da célula)</h3>
<table border="1" cellspacing="0" cellpadding="4" width="100%">
<tr bgcolor="{MARCA_CLARA}"><th>Célula</th><th>Resultado</th><th>Motivo</th></tr>
<tr><td><code>1.234,56</code></td><td class="ok">1234,56</td><td>padrão BR</td></tr>
<tr><td><code>1234.56</code></td><td class="ok">1234,56</td><td>padrão US</td></tr>
<tr><td><code>12 CX</code></td><td class="ok">12</td><td>sufixo ignorado</td></tr>
<tr><td><code>1.234</code></td><td class="warn">1,234</td>
<td>um separador só: tratado como decimal</td></tr>
<tr><td><code>#DIV/0!</code></td><td class="ok">vazio → 0</td>
<td>sentinela de erro</td></tr>
</table>

<h2>9. Importação × inserção manual</h2>
<table border="1" cellspacing="0" cellpadding="4" width="100%">
<tr bgcolor="{MARCA_CLARA}"><th>Aspecto</th><th>Importação</th>
<th>Inserção manual</th></tr>
<tr><td>Código obrigatório</td><td class="ok">Sim</td><td class="ok">Sim</td></tr>
<tr><td>Descrição obrigatória</td>
<td class="ok">Sim (com fallback nas abas auxiliares)</td>
<td class="ok">Sim (validada na tela)</td></tr>
<tr><td>Duplicidade de código</td><td>1ª ocorrência vence</td>
<td>Editar o cadastro existente (aviso de substituição)</td></tr>
<tr><td>Valores numéricos vazios</td><td>→ 0</td><td>→ 0 (padrão do campo)</td></tr>
<tr><td>Valor unitário / cubagem vazios</td><td>→ não informado</td>
<td>→ não informado (campo vazio)</td></tr>
<tr><td>Formato numérico aceito</td><td>BR e US (1.234,56 / 1234.56)</td>
<td>BR e US (aceita vírgula ou ponto)</td></tr>
<tr><td>Origem do registro</td><td>Excel / Sankhya</td><td>Manual</td></tr>
<tr><td>Preservação de edições manuais</td>
<td>Sim, na estratégia "preservar manual" (padrão)</td>
<td>Campos alterados podem ser marcados como manuais</td></tr>
</table>
<p>As regras de normalização numérica e de obrigatoriedade de descrição foram
<b>unificadas</b>: importar ou digitar o mesmo conteúdo produz o mesmo produto.</p>

<h2>10. Orientações práticas (checklist)</h2>
<ul>
<li>Mantenha a aba <b>Entrada de Produtos</b> como fonte principal dos dados.</li>
<li>Não deixe <b>código</b> nem <b>descrição</b> vazios nas linhas que deseja
importar.</li>
<li>Evite <b>códigos repetidos</b>: apenas a primeira linha do código é usada.</li>
<li>Preencha números preferencialmente como <b>valor numérico</b> na célula;
se usar texto, adote <code>1.234,56</code> (BR) para evitar ambiguidade.</li>
<li>Corrija resultados de fórmula que apareçam como <code>#N/A</code> ou
<code>#REF!</code>: eles são tratados como vazio.</li>
<li>Confira a <b>prévia</b> antes de aplicar: novos, existentes, duplicados e
inválidos já refletem o resultado final.</li>
<li>Ao importar sobre uma base editada à mão, prefira a estratégia
<b>"preservar manual"</b> para não sobrescrever ajustes feitos no aplicativo.</li>
</ul>

<h2>11. Ambiguidades e decisões explícitas</h2>
<ul>
<li><b>Separador único</b> (<code>1.234</code> ou <code>1,234</code>): como não há
como distinguir milhar de decimal, o sistema trata como <b>decimal</b>.</li>
<li><b>Vírgula e ponto juntos</b> (<code>1,234.56</code>): assume-se a convenção
brasileira (vírgula = decimal). Recomenda-se o formato BR.</li>
<li><b>Estoque de segurança</b>: valores digitados manualmente na coluna T
prevalecem sobre o cálculo da planilha; quando a célula é fórmula, o cálculo da
planilha é respeitado.</li>
<li><b>Sentinelas de erro</b> são sempre vazio — nunca viram descrição nem
número.</li>
</ul>

<p class="sub">Documento gerado automaticamente a partir do comportamento
implementado do sistema. Em caso de divergência, prevalece o código-fonte dos
módulos de importação.</p>

</body></html>"""


def gerar_pdf(destino: Path = DESTINO_PADRAO) -> Path:
    """Renderiza o HTML em PDF (A4) e salva em ``destino``."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    # Import tardio: só exige Qt quando o script é realmente executado.
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
    from PySide6.QtPrintSupport import QPrinter
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    _ = app  # mantém a referência viva durante a renderização

    documento = QTextDocument()
    documento.setHtml(montar_html())

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(destino))
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageMargins(QMarginsF(15, 15, 15, 15),
                           QPageLayout.Unit.Millimeter)

    documento.print_(printer)
    return destino


def main() -> int:
    destino = gerar_pdf()
    print(f"PDF gerado: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
