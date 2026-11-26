import { useEffect, useState } from "react";
import { LayoutDashboard, Boxes, TrendingUp, BarChart3, RefreshCcw, Menu, Download, X } from "lucide-react";
import { chamar, invalidarCacheCliente } from "./api/client";
import type { DadosPainel, DetalheIndicador, IndicadorItem } from "./types";
import { DonutChart } from "./components/DonutChart";
import { Tabela } from "./components/Tabela";
import "./index.css";
import VendasLinha from "./pages/VendasLinha";
import VendasGrupo from "./pages/VendasGrupo";
import Abc from "./pages/Abc";
import Rop from "./pages/Rop";
import Consumo from "./pages/Consumo";

const MENU = [
  { id: "painel", rotulo: "Painel", icone: <LayoutDashboard size={18} /> },
  { id: "vendas_linha", rotulo: "Vendas por Linha", icone: <Boxes size={18} /> },
  { id: "vendas_grupo", rotulo: "Vendas por Grupo", icone: <Boxes size={18} /> },
  { id: "abc", rotulo: "Curva ABC", icone: <BarChart3 size={18} /> },
  { id: "rop", rotulo: "Ponto de Ressuprimento", icone: <TrendingUp size={18} /> },
  { id: "consumo", rotulo: "Média de Consumo", icone: <RefreshCcw size={18} /> },
];

const CORES: Record<string, { cor: string; fundo: string }> = {
  marca: { cor: "#ED9420", fundo: "#FDF2E2" },
  queimada: { cor: "#D97B2B", fundo: "#FDF2E2" },
  ambar: { cor: "#E0901F", fundo: "#FBF0DC" },
  alerta: { cor: "#E0901F", fundo: "#FBF0DC" },
  verde: { cor: "#2E9E6B", fundo: "#E7F6EE" },
  vermelho: { cor: "#D64541", fundo: "#FBEAE8" },
};

const ICONES: Record<string, React.ElementType> = {
  ocupacao: GaugeIcon,
  pallets_ocupados: LayersIcon,
  pallets_disponiveis: PackageCheckIcon,
  venda: TrendingUpIcon,
  excedente: BoxesIcon,
  negativa: AlertTriangleIcon,
  ocupacao_fisica: WarehouseIcon,
  volumes_compra: ShoppingCartIcon,
  mais_vendido: ArrowUpRightIcon,
  menos_vendido: ArrowDownRightIcon,
  produtos: PackageIcon,
};

function GaugeIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 12a9 9 0 0 1-9 9 9 9 0 0 1-9-9 9 9 0 0 1 9-9 9 9 0 0 1 9 9Z"/><path d="M12 3v18"/><path d="M3 12h18"/></svg> }
function LayersIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg> }
function PackageCheckIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 8v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8"/><polyline points="6 9 12 15 18 9"/></svg> }
function TrendingUpIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg> }
function BoxesIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 8v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8"/><polyline points="18 6 12 10 6 8"/><polyline points="3 16 18 16"/></svg> }
function AlertTriangleIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12" y2="17"/></svg> }
function WarehouseIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="3" y1="9" x2="21" y2="9"/><path d="M3 16h18"/><path d="M9 21V9"/><path d="M15 21V9"/></svg> }
function ShoppingCartIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2.05 2.05h2l1.66 17.46c.05.28.25.49.48.49h13.1c.23 0 .43-.21.48-.49l1.66-17.46h2"/><path d="M15 9h3l9 9H1"/></svg> }
function ArrowUpRightIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M13 7H7v6"/><path d="M22 17v-7l-12 7Z"/></svg> }
function ArrowDownRightIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M13 17H7v-6"/><path d="M22 7v7l-12-7Z"/></svg> }
function PackageIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 8v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8"/><polyline points="6 9 12 15 18 9"/></svg> }

export function renderCard(chave: string, ind: IndicadorItem, aoClicar?: (chave: string) => void) {
  const paleta = CORES[ind.tom] || CORES.marca;
  const Icone = ICONES[chave] || PackageIcon;
  const pct = ind.fracao != null ? Math.min(Math.max(ind.fracao * 100, 0), 100) : null;

  return (
    <button
      key={chave}
      type="button"
      className="kpi-card"
      style={{ borderLeft: `4px solid ${paleta.cor}` }}
      title={ind.valor_completo ? `${ind.valor_completo} — ${ind.dica}` : ind.dica}
      onClick={() => aoClicar && aoClicar(chave)}
    >
      <div className="kpi-top">
        <span className="kpi-titulo">{ind.titulo}</span>
        <div className="kpi-badge" style={{ background: paleta.fundo, color: paleta.cor }}>
          <Icone size={16} />
        </div>
      </div>
      <div className="kpi-valor">
        <span className="valor">{ind.valor}</span>
        {ind.unidade && <span className="unidade">{ind.unidade}</span>}
      </div>
      {pct !== null && (
        <div className="progress">
          <div className="progress-bar" style={{ width: `${pct}%`, background: paleta.cor }} />
        </div>
      )}
      <div className="kpi-legenda">
        <span>{ind.legenda}</span>
        <span className="detalhar">Detalhar →</span>
      </div>
    </button>
  );
}

const fmtPaletes = (v: number) =>
  v.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 1 });

export default function App() {
  const [aba, setAba] = useState<string>("painel");
  const [dados, setDados] = useState<DadosPainel | null>(null);
  const [detalhe, setDetalhe] = useState<DetalheIndicador | null>(null);
  const [status, setStatus] = useState<string>("");
  const [criterioAtivo, setCriterioAtivo] = useState<"volume" | "valor">("volume");

  const abrirDetalhe = async (chave: string) => {
    try {
      const det = await chamar<DetalheIndicador>("detalhe_indicador", { chave });
      setDetalhe(det);
    } catch (e: any) {
      setStatus(e.message || "Erro ao carregar detalhamento");
    }
  };

  const exportarDetalheWeb = (det: DetalheIndicador) => {
    const apiBase = (import.meta as any).env?.VITE_API_BASE || "/api";
    window.open(`${apiBase}/exportar_detalhe_indicador/${encodeURIComponent(det.chave)}?formato=xlsx`, "_blank");
  };

  const carregar = async () => {
    try {
      setStatus("Carregando…");
      const d = await chamar<DadosPainel>("painel");
      setDados(d);
      setCriterioAtivo((d.criterio_abc || "volume") as "volume" | "valor");
      setStatus("");
    } catch (e: any) {
      setStatus(e.message || "Erro ao carregar");
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const trocarCriterioAbc = async (novo: "volume" | "valor") => {
    try {
      await chamar("definir_criterio_abc", { criterio: novo });
      invalidarCacheCliente();
      await carregar();
      setStatus(`Critério ABC alterado para ${novo === "volume" ? "Volume (unidades)" : "Valor (R$)"}`);
    } catch (e: any) {
      setStatus(e.message || "Erro ao alterar critério");
    }
  };

  const conteudo = !dados ? (
    <>
      <div className="sidebar">
        <div className="sidebar-header">
          <div className="brand-title">Gestão de Estoque</div>
          <div className="brand-sub">Web • v1.0.0</div>
        </div>
        <nav className="sidebar-nav">
          {MENU.map((item) => (
            <button
              key={item.id}
              className={`nav-btn ${aba === item.id ? "ativo" : ""}`}
              onClick={() => setAba(item.id)}
            >
              {item.icone}
              <span>{item.rotulo}</span>
            </button>
          ))}
        </nav>
      </div>
      <div className="main-area">
        <div
          style={{
            padding: 48,
            textAlign: "center",
            color: "#8C8377",
            fontWeight: 600,
          }}
        >
          {status || "Carregando dados…"}
        </div>
      </div>
    </>
  ) : (
    <>
      <div className="sidebar">
        <div className="sidebar-header">
          <div className="brand-title">Gestão de Estoque</div>
          <div className="brand-sub">Web • v1.0.0</div>
        </div>
        <nav className="sidebar-nav">
          {MENU.map((item) => (
            <button
              key={item.id}
              className={`nav-btn ${aba === item.id ? "ativo" : ""}`}
              onClick={() => setAba(item.id)}
            >
              {item.icone}
              <span>{item.rotulo}</span>
            </button>
          ))}
        </nav>
        {status && (
          <div className="sidebar-status" style={{ padding: "12px 16px", fontSize: "11px", color: "#D64541", background: "#FBEAE8" }}>
            {status}
          </div>
        )}
      </div>
      <div className="main-area">
        <header className="topbar">
          <button className="btn-sidebar-toggle" title="Menu">
            <Menu size={18} />
          </button>
          <div className="topbar-titles">
            <div className="topbar-title">Dashboard de Estoque</div>
            <div className="topbar-subtitle">Consulta gerencial — dados do Supabase (somente leitura)</div>
          </div>
          <div className="topbar-right">
            <span className="criterio-chip">
              Critério ABC:{" "}
              <button
                className={`btn ${criterioAtivo === "volume" ? "btn-primario" : ""}`}
                onClick={() => trocarCriterioAbc("volume")}
              >
                Volume (Padrão)
              </button>{" "}
              <button
                className={`btn ${criterioAtivo === "valor" ? "btn-primario" : ""}`}
                onClick={() => trocarCriterioAbc("valor")}
              >
                Valor (R$)
              </button>
            </span>
            <button className="btn btn-primario" onClick={carregar}>
              Atualizar
            </button>
          </div>
        </header>
        <main className="page-scroll">
          {aba === "painel" && (
            <div className="page-content">
              <div className="faixa-atualizacao">
                <div className="faixa-bloco">
                  <span className="faixa-rotulo">Última atualização</span>
                  <span className="faixa-valor">{dados.faixa.quando}</span>
                </div>
                <div className="faixa-divisor" />
                <button className="faixa-produtos-btn" onClick={() => abrirDetalhe("produtos")}>
                  <div className="faixa-rotulo">Produtos ativos</div>
                  <div className="faixa-valor">{dados.faixa.produtos}</div>
                </button>
                <div className="faixa-detalhe">{dados.faixa.detalhe}</div>
              </div>

              <div className="kpi-stack">
                <div className="kpi-row kpi-row-2">
                  {dados.layout.destaques.map((c) => {
                    const ind = (dados.indicadores as IndicadorItem[]).find((i) => i.chave === c);
                    return ind ? renderCard(c, ind, abrirDetalhe) : null;
                  })}
                </div>
                {dados.layout.fileiras.map((fila, idx) => (
                  <div key={idx} className={`kpi-row kpi-row-${fila.length}`}>
                    {fila.map((c) => {
                      const ind = (dados.indicadores as IndicadorItem[]).find((i) => i.chave === c);
                      return ind ? renderCard(c, ind, abrirDetalhe) : null;
                    })}
                  </div>
                ))}
              </div>

              <div className="graficos-grid">
                {/* Ocupação física do galpão — informação exclusiva deste gráfico */}
                <div className="cartao">
                  <div className="cartao-header">
                    <div>
                      <h3 className="cartao-titulo">Ocupação do Galpão</h3>
                      <div className="cartao-subtitulo">
                        Capacidade física: {fmtPaletes(dados.ocupacao_galpao.capacidade_piso)} piso +{" "}
                        {fmtPaletes(dados.ocupacao_galpao.capacidade_gondolas)} gôndolas ={" "}
                        {fmtPaletes(dados.ocupacao_galpao.capacidade_total)} paletes
                      </div>
                    </div>
                  </div>
                  {!dados.ocupacao_galpao.ativo ? (
                    <div style={{ padding: 48, textAlign: "center", color: "#8C8377", fontWeight: 600 }}>
                      Sem dados de ocupação do galpão.
                    </div>
                  ) : (
                    <div style={{ padding: "10px 16px 16px" }}>
                      {dados.ocupacao_galpao.inconsistente && (
                        <div className="alerta-box perigo" style={{ marginBottom: 12 }}>
                          {dados.ocupacao_galpao.mensagem}
                        </div>
                      )}
                      <DonutChart
                        dados={[
                          {
                            nome: "Ocupado",
                            valor: dados.ocupacao_galpao.ocupado_grafico,
                            // Nunca exibir absoluto negativo; o alerta sinaliza o dado inválido.
                            exibicao: Math.max(dados.ocupacao_galpao.ocupado, 0),
                            percentual: dados.ocupacao_galpao.percentual_ocupado,
                            cor: "#D97B2B",
                          },
                          {
                            nome: "Disponível",
                            valor: dados.ocupacao_galpao.disponivel_grafico,
                            exibicao: dados.ocupacao_galpao.disponivel,
                            percentual: dados.ocupacao_galpao.percentual_disponivel,
                            cor: "#2E9E6B",
                          },
                        ]}
                        percentualCentral={dados.ocupacao_galpao.percentual_ocupado}
                        rotuloCentral="ocupado"
                        totalLabel="Capacidade total"
                        totalValor={`${fmtPaletes(dados.ocupacao_galpao.capacidade_total)} paletes`}
                      />
                    </div>
                  )}
                </div>

                <div className="cartao">
                  <div className="cartao-header">
                    <div>
                      <h3 className="cartao-titulo">Classificação ABC ({criterioAtivo === "valor" ? "por Valor R$" : "por Volume"})</h3>
                      <div className="cartao-subtitulo">Limites 2026: A ≤ 80% • B ≤ 95% • C &gt; 95%</div>
                    </div>
                  </div>
                  <div className="abc-resumo">
                    <span>Classe A: <strong>{dados.abc.A}</strong></span>
                    <span>Classe B: <strong>{dados.abc.B}</strong></span>
                    <span>Classe C: <strong>{dados.abc.C}</strong></span>
                  </div>
                </div>

                <div className="cartao">
                  <div className="cartao-header">
                    <div>
                      <h3 className="cartao-titulo">Maiores vendas médias/mês</h3>
                      <div className="cartao-subtitulo">Top 10 por SKU — {criterioAtivo === "valor" ? "Valor R$" : "Volume"}</div>
                    </div>
                  </div>
                  <div style={{ maxHeight: 300, overflow: "auto" }}>
                    {dados.top_vendas.length === 0 ? (
                      <div style={{ padding: 48, textAlign: "center", color: "#8C8377" }}>Sem dados de giro</div>
                    ) : (
                      <div className="top10-list">
                        {dados.top_vendas.map((item) => (
                          <div key={item.codigo} className="top10-item" title={`SKU ${item.codigo} — ${item.nome}`}>
                            <span className="top10-cod">{item.codigo}</span>
                            <div className="top10-track">
                              <div className="top10-fill" style={{ width: "100%" }} />
                            </div>
                            <span className="top10-val">{item.valor_fmt}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {aba === "vendas_linha" && <VendasLinha />}
          {aba === "vendas_grupo" && <VendasGrupo />}
          {aba === "abc" && <Abc criterioAtivo={criterioAtivo} />}
          {aba === "rop" && <Rop />}
          {aba === "consumo" && <Consumo />}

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
                  <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <button
                      type="button"
                      className="btn btn-primario"
                      onClick={() => exportarDetalheWeb(detalhe)}
                      disabled={detalhe.linhas.length === 0}
                    >
                      <Download size={16} /> Exportar planilha…
                    </button>
                    <button type="button" className="btn" onClick={() => setDetalhe(null)}>
                      <X size={16} /> Fechar
                    </button>
                  </div>
                </div>
                <div className="modal-body">
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 16,
                      flexWrap: "wrap",
                      marginBottom: 8,
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                      <span style={{ fontSize: 24, fontWeight: 800, color: "#C8781A" }}>
                        {detalhe.valor}
                      </span>
                      {detalhe.unidade && (
                        <span style={{ fontSize: 13, color: "#8C8377", fontWeight: 600 }}>
                          {detalhe.unidade}
                        </span>
                      )}
                    </div>
                    {detalhe.resumo && detalhe.resumo.length > 0 && (
                      <div className="resumo-chips" style={{ flex: 1, minWidth: 320 }}>
                        {detalhe.resumo.map((item, idx) => (
                          <div className="resumo-chip" key={idx}>
                            <div className="resumo-chip-rotulo">{item.rotulo}</div>
                            <div className="resumo-chip-valor">{item.valor}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="alerta-box" style={{ marginBottom: 12 }}>{detalhe.criterio}</div>
                  <Tabela colunas={detalhe.colunas} linhas={detalhe.linhas} alturaMax={640} />
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
      </>
  );

  return (
    <div className="app-shell">
      {conteudo}
    </div>
  );
}