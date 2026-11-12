import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Boxes,
  Clock,
  Gauge,
  Layers,
  Package,
  PackageCheck,
  ShoppingCart,
  TrendingUp,
  Warehouse,
  X,
} from "lucide-react";
import {
  chamar,
  invalidarCacheCliente,
  type DadosPainel,
  type DetalheIndicador,
  type IndicadorItem,
} from "../api/ponte";
import { DataTable } from "../components/DataTable";

const COR_TOM: Record<string, { cor: string; fundo: string }> = {
  marca: { cor: "var(--marca)", fundo: "var(--marca-clara)" },
  queimada: { cor: "var(--marca-queimada)", fundo: "var(--marca-clara)" },
  ambar: { cor: "var(--marca-ambar)", fundo: "var(--ambar-claro)" },
  alerta: { cor: "var(--ambar)", fundo: "var(--ambar-claro)" },
  verde: { cor: "var(--verde)", fundo: "var(--verde-claro)" },
  vermelho: { cor: "var(--vermelho)", fundo: "var(--vermelho-claro)" },
};

function iconeIndicador(chave: string) {
  switch (chave) {
    case "ocupacao":
    case "ocupacao_projetada":
      return <Gauge size={16} />;
    case "pallets_ocupados":
      return <Layers size={16} />;
    case "pallets_disponiveis":
      return <PackageCheck size={16} />;
    case "venda":
      return <TrendingUp size={16} />;
    case "excedente":
      return <Boxes size={16} />;
    case "negativa":
    case "itens_deficit":
      return <AlertTriangle size={16} />;
    case "ocupacao_fisica":
      return <Warehouse size={16} />;
    case "volumes_compra":
      return <ShoppingCart size={16} />;
    case "mais_vendido":
      return <ArrowUpRight size={16} />;
    case "menos_vendido":
      return <ArrowDownRight size={16} />;
    default:
      return <Package size={16} />;
  }
}

interface Props {
  aoStatus: (msg: string) => void;
}

export const PaginaPainel: React.FC<Props> = ({ aoStatus }) => {
  const [dados, setDados] = useState<DadosPainel | null>(null);
  const [detalhe, setDetalhe] = useState<DetalheIndicador | null>(null);
  const [modalAbc, setModalAbc] = useState<{
    classe: string;
    nomes: string[];
    itens?: { codigo: string; descricao: string }[];
  } | null>(null);

  const carregar = async (forcar = false) => {
    try {
      const d = await chamar<DadosPainel>("painel", forcar ? { forcar: true } : {});
      setDados(d);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const trocarCriterioAbc = async (novo: "volume" | "valor") => {
    try {
      await chamar("definir_criterio_abc", { criterio: novo });
      invalidarCacheCliente();
      await carregar(true);
      aoStatus(`Critério ABC alterado para ${novo === "volume" ? "Volume (unidades)" : "Valor (R$)"}`);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const abrirDetalhe = async (chave: string) => {
    try {
      const det = await chamar<DetalheIndicador>("detalhe_indicador", { chave });
      setDetalhe(det);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const abrirCategoriaAbc = async (classe: "A" | "B" | "C") => {
    try {
      const cat = await chamar<{
        classe: string;
        nomes: string[];
        itens?: { codigo: string; descricao: string }[];
      }>("categoria_abc", { classe });
      setModalAbc(cat);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  if (!dados) {
    return <div className="cartao">Carregando indicadores do estoque…</div>;
  }

  const criterioAtivo = dados.criterio_abc || "volume";
  const porChave: Record<string, IndicadorItem> = {};
  for (const ind of dados.indicadores) {
    porChave[ind.chave] = ind;
  }

  const renderCard = (chave: string) => {
    const ind = porChave[chave];
    if (!ind) return null;
    const paleta = COR_TOM[ind.tom] || COR_TOM.marca;
    const pctBarra =
      typeof ind.fracao === "number" ? Math.min(Math.max(ind.fracao * 100, 0), 100) : null;
    return (
      <button
        key={ind.chave}
        type="button"
        className={`kpi-card ${ind.destaque ? "destaque" : ""}`}
        style={
          {
            "--kpi-cor": paleta.cor,
            "--kpi-fundo": paleta.fundo,
          } as React.CSSProperties
        }
        title={ind.valor_completo ? `${ind.valor_completo} — ${ind.dica}` : ind.dica}
        onClick={() => abrirDetalhe(ind.chave)}
        data-testid={`kpi-${ind.chave}`}
      >
        <div className="kpi-top">
          <span className="kpi-titulo">{ind.titulo}</span>
          <span className="kpi-icon-badge">{iconeIndicador(ind.chave)}</span>
        </div>
        <div className="kpi-valor-linha">
          <span className="kpi-valor" title={ind.valor_completo || ind.valor}>
            {ind.valor}
          </span>
          {ind.unidade && <span className="kpi-unidade">{ind.unidade}</span>}
        </div>
        {pctBarra !== null && (
          <div className="kpi-progress">
            <div className="kpi-progress-bar" style={{ width: `${pctBarra.toFixed(1)}%` }} />
          </div>
        )}
        <div className="kpi-legenda">
          <span>{ind.legenda}</span>
          <span style={{ fontSize: 11, color: "var(--marca-escura)", fontWeight: 600 }}>
            Detalhar →
          </span>
        </div>
      </button>
    );
  };

  const maxAbc = Math.max(dados.abc.A, dados.abc.B, dados.abc.C, 1);
  const somaAbc = dados.abc.A + dados.abc.B + dados.abc.C;
  const maxTop = Math.max(...dados.top_vendas.map((t) => t.valor), 1);

  return (
    <div className="page-stack">
      {/* Faixa de última atualização + contagem compacta de produtos ativos + Seletor ABC */}
      <div className="faixa-atualizacao">
        <div className="faixa-acento" />
        <div className="faixa-bloco">
          <span className="faixa-rotulo">
            <Clock size={11} style={{ verticalAlign: "-1px", marginRight: 4 }} />
            Última atualização
          </span>
          <span className="faixa-valor">{dados.faixa.quando}</span>
        </div>
        <div className="faixa-divisor" />
        <button
          type="button"
          className="faixa-produtos-btn"
          title="Total de produtos que entram nas contas do estoque. Clique para ver a lista."
          onClick={() => abrirDetalhe("produtos")}
        >
          <div className="faixa-rotulo">Produtos ativos</div>
          <div className="faixa-valor" data-testid="faixa-produtos">
            {dados.faixa.produtos}
          </div>
        </button>
        <div className="faixa-detalhe">{dados.faixa.detalhe}</div>
        <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 6 }}>
          <span style={{ fontSize: 11.5, color: "var(--cinza-suave)", fontWeight: 600 }}>
            Critério ABC:
          </span>
          <button
            type="button"
            className={`btn ${criterioAtivo === "volume" ? "btn-primario" : ""}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            onClick={() => trocarCriterioAbc("volume")}
            data-testid="seletor-abc-volume"
          >
            Volume (Padrão)
          </button>
          <button
            type="button"
            className={`btn ${criterioAtivo === "valor" ? "btn-primario" : ""}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            onClick={() => trocarCriterioAbc("valor")}
            data-testid="seletor-abc-valor"
          >
            Valor (R$)
          </button>
        </div>
      </div>

      {/* 12 indicadores: 2 destaques no topo (50/50) + 3 fileiras (4 + 3 + 3) */}
      <div className="kpi-stack" data-testid="barra-resumo">
        <div className="kpi-row kpi-row-2">
          {dados.layout.destaques.map((c) => renderCard(c))}
        </div>
        {dados.layout.fileiras.map((fila, idx) => (
          <div key={idx} className={`kpi-row kpi-row-${fila.length}`}>
            {fila.map((c) => renderCard(c))}
          </div>
        ))}
      </div>

      {/* Gráficos: Classificação ABC e Top 10 Vendas */}
      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">
                Classificação ABC ({criterioAtivo === "valor" ? "por Valor R$" : "por Volume"})
              </h3>
              <div className="cartao-subtitulo">
                Limites 2026: A ≤ 80% • B ≤ 95% • C &gt; 95% — Clique para ver os SKUs
              </div>
            </div>
          </div>

          {somaAbc === 0 ? (
            <div style={{ padding: 48, textAlign: "center", color: "var(--cinza-suave)" }}>
              Sem dados de giro
            </div>
          ) : (
            <div className="abc-chart">
              {(
                [
                  { cls: "A", val: dados.abc.A, cor: "var(--verde)" },
                  { cls: "B", val: dados.abc.B, cor: "var(--marca-ambar)" },
                  { cls: "C", val: dados.abc.C, cor: "var(--vermelho)" },
                ] as const
              ).map(({ cls, val, cor }) => {
                const h = Math.max((val / maxAbc) * 155, 10);
                return (
                  <button
                    key={cls}
                    type="button"
                    className="abc-col"
                    onClick={() => abrirCategoriaAbc(cls)}
                    title={`Ver produtos da Classe ${cls} (${val})`}
                  >
                    <span className="abc-bar-val">{val}</span>
                    <div
                      className="abc-bar"
                      style={{ height: `${h}px`, background: cor }}
                    />
                    <span className="abc-label">Classe {cls}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">
                Maiores vendas médias/mês ({criterioAtivo === "valor" ? "Valor R$" : "Volume"})
              </h3>
              <div className="cartao-subtitulo">
                Top 10 por SKU — passe o mouse na barra para ver a descrição completa
              </div>
            </div>
          </div>

          {dados.top_vendas.length === 0 ? (
            <div style={{ padding: 48, textAlign: "center", color: "var(--cinza-suave)" }}>
              Sem dados de giro
            </div>
          ) : (
            <div className="top10-list">
              {dados.top_vendas.map((item) => {
                const pct = Math.max((item.valor / maxTop) * 100, 3);
                return (
                  <div
                    key={item.codigo}
                    className="top10-item"
                    title={`SKU ${item.codigo} — ${item.nome}\nVenda média/mês: ${item.valor_fmt}`}
                  >
                    <span className="top10-cod" title={item.nome}>
                      {item.codigo}
                    </span>
                    <div className="top10-track">
                      <div className="top10-fill" style={{ width: `${pct}%` }} />
                    </div>
                    <span className="top10-val">{item.valor_fmt}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Modal de Detalhe do Indicador */}
      {detalhe && (
        <div className="modal-backdrop" onClick={() => setDetalhe(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h3 className="cartao-titulo">{detalhe.titulo}</h3>
                <div className="cartao-subtitulo">
                  {detalhe.linhas.length} registro(s) encontrado(s)
                </div>
              </div>
              <button className="btn" onClick={() => setDetalhe(null)}>
                <X size={16} /> Fechar
              </button>
            </div>
            <div className="modal-body">
              <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                <span
                  style={{
                    fontSize: 28,
                    fontWeight: 800,
                    color: "var(--marca-escura)",
                  }}
                >
                  {detalhe.valor}
                </span>
                {detalhe.unidade && (
                  <span style={{ fontSize: 13, color: "var(--cinza-suave)", fontWeight: 600 }}>
                    {detalhe.unidade}
                  </span>
                )}
              </div>
              <div className="alerta-box">{detalhe.criterio}</div>
              <DataTable
                colunas={detalhe.colunas}
                linhas={detalhe.linhas}
                mostrarBuscaInterna
                placeholderBusca="Pesquisar nos registros…"
                alturaMax={420}
                vazioTexto="Nenhum registro para este indicador."
              />
            </div>
          </div>
        </div>
      )}

      {/* Modal da Categoria ABC */}
      {modalAbc && (
        <div className="modal-backdrop" onClick={() => setModalAbc(null)}>
          <div className="modal-card pequeno" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h3 className="cartao-titulo">
                  Produtos da categoria {modalAbc.classe} ({criterioAtivo === "valor" ? "Valor" : "Volume"})
                </h3>
                <div className="cartao-subtitulo">{modalAbc.nomes.length} produto(s)</div>
              </div>
              <button className="btn" onClick={() => setModalAbc(null)}>
                <X size={16} /> Fechar
              </button>
            </div>
            <div className="modal-body">
              <DataTable
                colunas={modalAbc.itens?.length ? ["SKU", "Produto"] : ["Produto"]}
                linhas={
                  modalAbc.itens?.length
                    ? modalAbc.itens.map((it) => [{ t: it.codigo }, { t: it.descricao }])
                    : modalAbc.nomes.map((n) => [{ t: n }])
                }
                mostrarBuscaInterna
                placeholderBusca="Filtrar SKU ou produto…"
                alturaMax={380}
                vazioTexto="Nenhum produto nesta categoria."
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
