"""Testes da camada de aplicação (Fachada) e da lógica de atualização."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from gestao_estoque import config
from gestao_estoque.api.fachada import ErroFachada, Fachada
from gestao_estoque.api.formatacao import fmt_num
from gestao_estoque.atualizacao import canal, instalador, versao
from gestao_estoque.atualizacao.servico import ServicoAtualizacao
from gestao_estoque.services import estoque_service

TITULOS_ESPERADOS = [
    "Venda média / mês",
    "Estoque excedente",
    "Disponibilidade negativa",
    "Itens com déficit",
    "Compra recomendada",
    "Mais vendido (média/mês)",
    "Menos vendido (média/mês)",
]


# ---------------------------------------------------------------------------
# 1) Fachada — Painel e detalhes (paridade com test_dashboard.py)
# ---------------------------------------------------------------------------

def test_fachada_painel_indicadores_na_ordem_e_layout(conexao):
    f = Fachada(conexao)
    dados = f.painel()
    inds = dados["indicadores"]
    assert len(inds) == 7
    assert [i["titulo"] for i in inds] == TITULOS_ESPERADOS

    layout = dados["layout"]
    assert layout["destaques"] == ["mais_vendido", "menos_vendido"]
    assert [len(f_) for f_ in layout["fileiras"]] == [3, 2]
    # Ocupação saiu dos cartões: é exclusiva do donut da seção de gráficos.
    chaves = [i["chave"] for i in inds]
    assert "ocupacao" not in chaves
    assert "pallets_ocupados" not in chaves
    assert "pallets_disponiveis" not in chaves
    # Os 5 primeiros têm unidade explícita; os 2 destaques têm legenda ("un./mês")
    for i in inds[:5]:
        assert i["unidade"] != ""
    for i in inds[5:]:
        assert i["unidade"] == ""
        assert "un./mês" in i["legenda"]


def test_fachada_produtos_na_faixa_e_detalhes_consistentes(conexao):
    f = Fachada(conexao)
    ind = estoque_service.indicadores_dashboard(conexao)
    painel = f.painel()
    assert painel["faixa"]["produtos"] == fmt_num(ind.total_produtos)

    det_prod = f.detalhe_indicador("produtos")
    assert len(det_prod["linhas"]) == ind.total_produtos

    casos = {
        "negativa": ind.disponibilidade_negativa,
        "excedente": ind.com_excedente_demanda,
        "itens_deficit": ind.itens_com_deficit,
    }
    for chave, valor in casos.items():
        det = f.detalhe_indicador(chave)
        assert len(det["linhas"]) == valor, chave


def test_fachada_todas_as_chaves_de_detalhe_e_abc(conexao, tmp_path):
    f = Fachada(conexao)
    chaves = [
        "produtos", "ocupacao", "pallets_ocupados",
        "pallets_disponiveis", "venda", "excedente", "negativa",
        "itens_deficit", "volumes_compra",
        "mais_vendido", "menos_vendido",
    ]
    for c in chaves:
        det = f.detalhe_indicador(c)
        assert det["colunas"], c
        assert det["criterio"], c
        destino = tmp_path / f"export_{c}.xlsx"
        res_exp = f.exportar_tabela_detalhe(det["titulo"], det["colunas"], det["linhas"], str(destino))
        assert Path(res_exp["caminho"]).exists()
        assert res_exp["linhas"] == len(det["linhas"])

    det_compra = f.detalhe_indicador("volumes_compra")
    assert "Peso total (kg)" in det_compra["colunas"]
    assert "Volume total (m³)" in det_compra["colunas"]
    assert "Origem" in det_compra["colunas"]
    assert len(det_compra.get("resumo", [])) >= 2
    if det_compra["linhas"]:
        assert len(det_compra["linhas"][0]) == 8

    for chave_pv in ("produtos", "venda", "mais_vendido", "menos_vendido",
                     "excedente", "itens_deficit", "volumes_compra", "negativa"):
        det_pv = f.detalhe_indicador(chave_pv)
        resumo_pv = det_pv.get("resumo", [])
        assert len(resumo_pv) >= 2, chave_pv
        assert any("Peso" in r["rotulo"] for r in resumo_pv), chave_pv
        assert any("Volume" in r["rotulo"] for r in resumo_pv), chave_pv

    rep = f.reposicao()
    assert "Peso total (kg)" in rep["linhas"]["colunas"]
    assert "Volume total (m³)" in rep["linhas"]["colunas"]

    # Fluxo: Compra sugerida -> Escolher com déficit/negativo -> marcar -> confirmar -> Compra sugerida -> remover sugerido
    det_def = f.detalhe_indicador("itens_deficit")
    todos_def = [l[0]["t"] for l in det_def["linhas"]]
    if todos_def:
        f.confirmar_selecao_origem_compra(
            origem="itens_deficit",
            codigos_selecionados=todos_def,
            codigos_universo=todos_def,
        )
        det_compra_pos = f.detalhe_indicador("volumes_compra")
        cods_em_compra = {l[0]["t"] for l in det_compra_pos["linhas"]}
        assert set(todos_def).issubset(cods_em_compra)
        # Na tabela de déficit, todos os selecionados ficam destacados em 'selecionados'
        det_def_pos = f.detalhe_indicador("itens_deficit")
        assert set(det_def_pos["selecionados"]) == set(todos_def)
        # Ao remover um sugerido, ele sai de Compra sugerida e volta a ficar não selecionado em Déficit
        alvo_rem = todos_def[0]
        f.remover_compra_sugerida(alvo_rem)
        det_compra_rem = f.detalhe_indicador("volumes_compra")
        assert alvo_rem not in {l[0]["t"] for l in det_compra_rem["linhas"]}
        det_def_rem = f.detalhe_indicador("itens_deficit")
        assert alvo_rem in [l[0]["t"] for l in det_def_rem["linhas"]]
        assert alvo_rem not in det_def_rem["selecionados"]
        # Restaura estado limpo
        f.salvar_compra_manual([])
        estoque_service.definir_skus_compra_excluidos(conexao, [])
        f._invalidar_cache()

    det_neg = f.detalhe_indicador("negativa")
    todos_neg = [l[0]["t"] for l in det_neg["linhas"]]
    if todos_neg:
        alvo_neg = todos_neg[0]
        f.confirmar_selecao_origem_compra(
            origem="negativa",
            codigos_selecionados=[alvo_neg],
            codigos_universo=todos_neg,
        )
        assert alvo_neg in {l[0]["t"] for l in f.detalhe_indicador("volumes_compra")["linhas"]}
        assert alvo_neg in f.detalhe_indicador("negativa")["selecionados"]
        f.remover_compra_sugerida(alvo_neg)
        assert alvo_neg not in {l[0]["t"] for l in f.detalhe_indicador("volumes_compra")["linhas"]}
        assert alvo_neg not in f.detalhe_indicador("negativa")["selecionados"]
        f.salvar_compra_manual([])
        estoque_service.definir_skus_compra_excluidos(conexao, [])
        f._invalidar_cache()

    with pytest.raises(ErroFachada):
        f.detalhe_indicador("inexistente")

    cat_a = f.categoria_abc("A")
    assert cat_a["classe"] == "A"
    assert cat_a["nomes"] == sorted(cat_a["nomes"])


def test_fachada_painel_sem_dados(conexao_vazia):
    f = Fachada(conexao_vazia)
    dados = f.painel()
    assert dados["faixa"]["produtos"] == "0"
    assert dados["faixa"]["vazio"] is True
    by_key = {i["chave"]: i for i in dados["indicadores"]}
    assert by_key["mais_vendido"]["valor"] == "—"
    assert by_key["menos_vendido"]["legenda"] == "Sem dados de giro"


def test_fachada_crud_produto_e_norma(conexao_vazia):
    f = Fachada(conexao_vazia)
    salvo = f.salvar_produto({
        "codigo": "P999",
        "descricao": "Produto Teste",
        "unidade": "UN",
        "estoque": 50,
        "disponivel": 40,
    })
    assert salvo["codigo"] == "P999"
    obtido = f.obter_produto("P999")
    assert obtido is not None and obtido["descricao"] == "Produto Teste"

    # Atualização marca campo manual
    atual = f.salvar_produto({
        "codigo": "P999",
        "descricao": "Produto Teste Editado",
        "unidade": "UN",
        "estoque": 50,
        "disponivel": 40,
    }, codigo_original="P999", marcar_manual=True)
    assert "descricao" in atual["manuais"]

    # Norma personalizada
    n = f.salvar_norma("P999", True, 120)
    assert n["usar_personalizada"] is True
    assert n["norma_personalizada"] == 120

    f.excluir_produto("P999")
    assert f.obter_produto("P999") is None


# ---------------------------------------------------------------------------
# 2) Atualização automática (semver, manifesto, SHA-256, extração e serviço)
# ---------------------------------------------------------------------------

def test_versao_semver():
    assert versao.parse("v1.2.3") == (1, 2, 3)
    assert versao.parse("1.2") == (1, 2, 0)
    assert versao.eh_mais_nova("1.1.0", "1.0.9") is True
    assert versao.eh_mais_nova("1.0.0", "1.0.0") is False
    assert versao.eh_mais_nova("0.9.9", "1.0.0") is False
    with pytest.raises(versao.VersaoInvalida):
        versao.parse("abc")


def test_canal_manifesto_download_e_validacao_sha256(tmp_path: Path):
    # Cria um pacote .zip válido com GestaoEstoque.exe simulado
    pacote_src = tmp_path / "GestaoEstoque-1.2.0.zip"
    with zipfile.ZipFile(pacote_src, "w") as zf:
        zf.writestr("GestaoEstoque/GestaoEstoque.exe", b"binario-simulado-v1.2.0")
        zf.writestr("GestaoEstoque/README.txt", "notas")
    sha = hashlib.sha256(pacote_src.read_bytes()).hexdigest()

    manifesto_path = tmp_path / "manifest.json"
    manifesto_path.write_text(json.dumps({
        "versao": "1.2.0",
        "url": "GestaoEstoque-1.2.0.zip",
        "sha256": sha,
        "notas": "Novo front-end em React",
        "minima_obrigatoria": "1.0.0",
        "publicado_em": "2026-10-29",
    }), encoding="utf-8")

    m = canal.ler_manifesto(str(manifesto_path))
    assert m.versao == "1.2.0"
    assert m.obrigatoria_para("0.9.0") is True
    assert m.obrigatoria_para("1.0.0") is False

    # Download com hash correto funciona
    destino = tmp_path / "baixado" / "pacote.zip"
    canal.baixar(m.url, destino, m.sha256)
    assert destino.exists()

    # Extração encontra a subpasta com o executável
    raiz = instalador.extrair_pacote(destino, tmp_path / "extraido", "GestaoEstoque.exe")
    assert (raiz / "GestaoEstoque.exe").exists()

    # Download com hash divergente é rejeitado e apaga o arquivo parcial
    destino_ruim = tmp_path / "baixado" / "ruim.zip"
    with pytest.raises(canal.ErroAtualizacao, match="SHA-256"):
        canal.baixar(m.url, destino_ruim, "0" * 64)
    assert not destino_ruim.exists()


def test_extracao_bloqueia_zip_slip(tmp_path: Path):
    malicioso = tmp_path / "mal.zip"
    with zipfile.ZipFile(malicioso, "w") as zf:
        zf.writestr("../fora.txt", "invalido")
    with pytest.raises(canal.ErroAtualizacao, match="fora da pasta"):
        instalador.extrair_pacote(malicioso, tmp_path / "dest", "GestaoEstoque.exe")


def test_servico_atualizacao_ciclo_completo(tmp_path: Path, conexao_vazia):
    pacote = tmp_path / "GestaoEstoque-2.0.0.zip"
    with zipfile.ZipFile(pacote, "w") as zf:
        zf.writestr("GestaoEstoque.exe", b"binario-2.0.0")
    sha = hashlib.sha256(pacote.read_bytes()).hexdigest()
    manifesto = tmp_path / "manifest.json"
    manifesto.write_text(json.dumps({
        "versao": "2.0.0",
        "url": "GestaoEstoque-2.0.0.zip",
        "sha256": sha,
        "notas": "Versão 2.0",
    }), encoding="utf-8")

    srv = ServicoAtualizacao(versao_local="1.0.0")
    f = Fachada(conexao_vazia, atualizador=srv)
    f.configurar_atualizacao(origem=str(manifesto), verificar_ao_iniciar=True)

    st = f.verificar_atualizacao()
    assert st["estado"] == "disponivel"
    assert st["versao_remota"] == "2.0.0"

    f.baixar_atualizacao()
    srv.aguardar_download(timeout=5)
    st2 = f.status_atualizacao()
    assert st2["estado"] == "pronto"

    # Preparação do script (simulando pasta do app)
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    script = instalador.preparar(
        "2.0.0", srv._pacote, None,
        app_dir=app_dir, exe_nome="GestaoEstoque.exe", pid=99999)
    assert script.exists()
    assert instalador.arquivo_pendente().exists()

    # Quando a nova versão sobe, confirma a inicialização e limpa o pendente
    assert instalador.confirmar_inicializacao("2.0.0") is True
    assert not instalador.arquivo_pendente().exists()
    assert instalador.flag_ok("2.0.0").exists()


def test_fachada_detalhe_indicador_aceita_forcar(conexao):
    f = Fachada(conexao)
    cached = f.detalhe_indicador("produtos")
    assert f.detalhe_indicador("produtos") is cached
    atualizado = f.detalhe_indicador("produtos", forcar=True)
    assert atualizado["chave"] == "produtos"
    assert atualizado is not cached


def test_fachada_reposicao_aceita_forcar_sqlite(conexao):
    f = Fachada(conexao)
    primeiro = f.reposicao()
    assert f.reposicao() is primeiro
    recalculado = f.reposicao(forcar=True)
    assert recalculado is not primeiro
    assert recalculado["total"] == primeiro["total"]
    assert "linhas" in recalculado and "historico" in recalculado


def test_fachada_reposicao_modo_supabase_sem_conn_e_forcar(monkeypatch):
    from gestao_estoque.domain.models import DemandaProduto2026, PosicaoEstoque, Produto
    from gestao_estoque.services import dados as dados_mod
    from gestao_estoque.services.dados import DadosOperacionais

    def _montar_dados(estoque: float, criterio: str = "valor") -> DadosOperacionais:
        prod = Produto(
            codigo="1001",
            descricao="Produto Supabase",
            unidade="UN",
            estoque=estoque,
            disponivel=estoque,
            status_cadastro="ATIVO",
            palete_cadastro=10.0,
        )
        pos = PosicaoEstoque(
            id=1, codigo="1001", rua=1, nivel=1, posicao=10,
            capacidade=100.0, laco=5.0, altura=2.0,
        )
        dem = DemandaProduto2026(
            codigo="1001",
            qtd_trimestre=920.0,
            valor_trimestre=9200.0,
            demanda_media_diaria=10.0,
            desvio_padrao_diario=2.0,
            dias_com_venda=60,
            dias_sem_venda=32,
            classe_abc_volume="A",
            classe_abc_valor="A",
        )
        return DadosOperacionais(
            produtos={"1001": prod},
            posicoes={"1001": pos},
            normas={},
            demandas={"1001": dem},
            usa_demanda_2026=True,
            criterio_abc=criterio,
        )

    chamadas = []

    def _fake_carregar_supabase(cliente):
        chamadas.append(cliente)
        return _montar_dados(estoque=5.0, criterio="volume")

    monkeypatch.setattr(dados_mod, "carregar_supabase", _fake_carregar_supabase)

    cliente_fake = object()
    f = Fachada(None, dados=_montar_dados(estoque=50.0), cliente_supabase=cliente_fake)

    inicial = f.reposicao()
    assert inicial["total"] == 1
    assert inicial["modo_2026"] is True
    assert inicial["criterio_abc"] == "valor"
    assert inicial["historico"]["linhas"] == []
    assert inicial["linhas"]["linhas"][0][9]["v"] == 50.0
    assert chamadas == []

    # Sem forcar retorna cache
    assert f.reposicao() is inicial

    # Com forcar recarrega dados do Supabase, preserva criterio_abc e recalcula
    atualizado = f.reposicao(forcar=True)
    assert len(chamadas) == 1
    assert atualizado is not inicial
    assert atualizado["criterio_abc"] == "valor"
    assert atualizado["linhas"]["linhas"][0][9]["v"] == 5.0


def test_ponte_web_despachar_reposicao_forcar(conexao):
    from gestao_estoque.ui.ponte import PonteWeb

    f = Fachada(conexao)
    ponte = PonteWeb(f)
    r1 = ponte.despachar("reposicao", {})
    assert r1["ok"] is True
    r2 = ponte.despachar("reposicao", {"forcar": True})
    assert r2["ok"] is True
    assert r2["dados"]["total"] == r1["dados"]["total"]


def test_fachada_reposicao_criterio_invalido_gera_erro_fachada(conexao):
    f = Fachada(conexao)
    with pytest.raises(ErroFachada):
        f.reposicao(criterio_abc="invalido")


def test_fachada_normas_modo_supabase_listar_obter_salvar_exportar(monkeypatch, tmp_path):
    from gestao_estoque.domain.models import NormaTransferencia, PosicaoEstoque, Produto
    from gestao_estoque.repositories import supabase_escrita, supabase_posicoes
    from gestao_estoque.services.dados import DadosOperacionais

    prod = Produto(codigo="2001", descricao="Produto Norma", unidade="CX", estoque=100.0, disponivel=100.0)
    pos = PosicaoEstoque(
        id=10, codigo="2001", und="CX", rua=2, nivel=1, posicao=5,
        capacidade=200.0, laco=10.0, altura=4.0, uso_por_pallet=4.0,
    )
    norma = NormaTransferencia(codigo="2001", norma_personalizada=None, usar_personalizada=False)
    dados = DadosOperacionais(
        produtos={"2001": prod},
        posicoes={"2001": pos},
        normas={"2001": norma},
        usa_demanda_2026=True,
    )

    chamadas_salvar = []

    class _FakePosRepo:
        def __init__(self, cliente):
            self.cliente = cliente

        def obter(self, codigo):
            return pos if str(codigo) == "2001" else None

    class _FakeEscritaRepo:
        def __init__(self, cliente):
            self.cliente = cliente

        def salvar_posicao(self, **kwargs):
            chamadas_salvar.append(kwargs)

    monkeypatch.setattr(supabase_posicoes, "RepositorioPosicoes", _FakePosRepo)
    monkeypatch.setattr(supabase_escrita, "RepositorioEscrita", _FakeEscritaRepo)

    f = Fachada(None, dados=dados, cliente_supabase=object())

    # Listar normas não quebra no modo Supabase
    tabela_normas = f.normas()
    assert len(tabela_normas["linhas"]) == 1
    assert tabela_normas["linhas"][0][0]["t"] == "2001"
    assert tabela_normas["linhas"][0][1]["t"] == "Produto Norma"
    assert tabela_normas["linhas"][0][2]["t"] == "Não"

    # Obter norma não quebra no modo Supabase
    obtida = f.obter_norma("2001")
    assert obtida == {
        "codigo": "2001",
        "descricao": "Produto Norma",
        "usar_personalizada": False,
        "norma_personalizada": 0,
    }

    # Salvar norma persiste via RPC e atualiza DadosOperacionais + cache imediatamente
    salva = f.salvar_norma("2001", True, 60)
    assert len(chamadas_salvar) == 1
    assert chamadas_salvar[0]["sku"] == 2001
    assert chamadas_salvar[0]["usar_personalizada"] is True
    assert chamadas_salvar[0]["norma_transferencia"] == 60.0
    assert salva["usar_personalizada"] is True
    assert salva["norma_personalizada"] == 60.0

    tabela_pos = f.normas()
    assert tabela_pos["linhas"][0][2]["t"] == "Sim"
    assert tabela_pos["linhas"][0][3]["v"] == 60.0

    # Exportar normas também funciona no modo Supabase
    arq = tmp_path / "normas_supabase.xlsx"
    res_exp = f.exportar("normas", str(arq))
    assert arq.exists()
    assert res_exp["linhas"] == 1


def test_preparar_instalacao_sem_conexao_local(monkeypatch, tmp_path):
    from gestao_estoque.atualizacao import instalador
    from gestao_estoque.services import backup_service

    srv = ServicoAtualizacao(versao_local="1.0.0")
    srv._estado = "pronto"
    srv._pacote = tmp_path / "pacote.zip"
    srv._manifesto = type("M", (), {"versao": "2.0.0"})()

    monkeypatch.setattr(instalador, "executando_empacotado", lambda: True)
    monkeypatch.setattr(
        backup_service, "criar_backup",
        lambda *a, **k: pytest.fail("não deve criar backup sem conexão SQLite"),
    )
    recebido = {}
    monkeypatch.setattr(
        instalador, "preparar",
        lambda versao, pacote, backup: (
            recebido.update(versao=versao, backup=backup) or tmp_path / "script.ps1"
        ),
    )

    script = srv.preparar_instalacao(None)
    assert script == tmp_path / "script.ps1"
    assert recebido == {"versao": "2.0.0", "backup": None}


def test_fachada_criar_backup_sem_conexao_local():
    f = Fachada(None)
    with pytest.raises(ErroFachada, match="modo Supabase"):
        f.criar_backup()


def test_fachada_apagar_importacoes_sem_conexao_local():
    f = Fachada(None)
    with pytest.raises(ErroFachada, match="modo Supabase"):
        f.apagar_importacoes()


def test_fachada_configurar_atualizacao_sem_conexao_local():
    f = Fachada(None)
    with pytest.raises(ErroFachada, match="modo Supabase"):
        f.configurar_atualizacao(origem="https://exemplo/manifest.json")


def test_preparar_instalacao_com_conexao_cria_backup(monkeypatch, tmp_path, conexao_vazia):
    from gestao_estoque.atualizacao import instalador
    from gestao_estoque.services import backup_service

    srv = ServicoAtualizacao(versao_local="1.0.0")
    srv._estado = "pronto"
    srv._pacote = tmp_path / "pacote.zip"
    srv._manifesto = type("M", (), {"versao": "2.0.0"})()

    monkeypatch.setattr(instalador, "executando_empacotado", lambda: True)
    backup = tmp_path / "backup.db"
    monkeypatch.setattr(backup_service, "criar_backup", lambda conn: backup)
    recebido = {}
    monkeypatch.setattr(
        instalador, "preparar",
        lambda versao, pacote, bkp: (
            recebido.update(backup=bkp) or tmp_path / "script.ps1"
        ),
    )

    assert srv.preparar_instalacao(conexao_vazia) == tmp_path / "script.ps1"
    assert recebido["backup"] == backup
