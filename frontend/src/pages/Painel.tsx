import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Boxes,
  Check,
  Clock,
  Download,
  Gauge,
  Layers,
  ListPlus,
  Package,
  PackageCheck,
  Search,
  ShoppingCart,
  TrendingUp,
  Warehouse,
  X,
} from "lucide-react";
import {
  arredondamentoVisualAtivo,
  chamar,
  invalidarCacheCliente,
  type CandidatoCompraManual,
  type DadosPainel,
  type DetalheIndicador,
  type IndicadorItem,
  type RespostaCandidatosCompra,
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

function ceilDec(v: number, dec: number): number {
  if (!Number.isFinite(v)) return v;
  const f = 10 ** dec;
  const scaled = v * f;
  const eps = Math.max(1, Math.abs(scaled)) * 1e-12;
  const res = Math.ceil(scaled - eps) / f;
  return res === 0 ? 0 : res;
}

function floorDec(v: number, dec: number): number {
  if (!Number.isFinite(v)) return v;
  const f = 10 ** dec;
  const scaled = v * f;
  const eps = Math.max(1, Math.abs(scaled)) * 1e-12;
  const res = Math.floor(scaled + eps) / f;
  return res === 0 ? 0 : res;
}

// Formata quantidades de paletes (arredonda para cima para inteiro quando ativo).
const formatarPaletes = (v: number) => {
  if (arredondamentoVisualAtivo()) {
    return ceilDec(v, 0).toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 0 });
  }
  return v.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 1 });
};

// Formata quantidades/unidades (arredonda para cima para inteiro quando ativo).
const formatarQuantidade = (v: number, dec = 2) => {
  if (arredondamentoVisualAtivo()) {
    return ceilDec(v, 0).toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 0 });
  }
  return v.toLocaleString("pt-BR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
};

// Valores monetários: R$ com 2 casas (arredonda para baixo para real inteiro quando ativo).
const formatarMoeda = (v: number) => {
  const n = arredondamentoVisualAtivo() ? floorDec(v, 0) : v;
  return n.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
};

// Percentuais seguem o padrão pt-BR (vírgula decimal).
const formatarPct = (v: number) =>
  `${v.toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;

interface FatiaDonut {
  nome: string;
  /** Valor usado para desenhar o arco (já limitado à capacidade). */
  valor: number;
  /** Valor exibido no tooltip/legenda (pode ser o bruto, acima da capacidade). */
  exibicao?: number;
  /** Percentual exibido; quando omitido, é calculado sobre o total dos arcos. */
  percentual?: number;
  cor?: string;
}

// Donut puro (SVG), sem dependências externas. Recebe os números já calculados
// pelo backend: o front-end apenas desenha e formata.
function DonutChart({
  dados,
  percentualCentral,
  rotuloCentral,
  centroValor,
  centroRotulo,
  tamanho = 210,
  formatar = formatarPaletes,
}: {
  dados: FatiaDonut[];
  percentualCentral?: number;
  rotuloCentral?: string;
  centroValor?: string;
  centroRotulo?: string;
  tamanho?: number;
  formatar?: (v: number) => string;
}) {
  const total = dados.reduce((s, d) => s + d.valor, 0);
  const cx = tamanho / 2;
  const cy = tamanho / 2;
  const r = tamanho * 0.38;
  const rInner = tamanho * 0.27;

  let acumulado = 0;
  const arcos = dados.map((d, indice) => {
    const fracao = total > 0 ? d.valor / total : 0;
    const angulo = fracao * 360;
    const startRad = acumulado * 2 * Math.PI - Math.PI / 2;
    acumulado += fracao;
    const endRad = acumulado * 2 * Math.PI - Math.PI / 2;
    const grandeArco = angulo > 180 ? 1 : 0;
    const x1 = cx + r * Math.cos(startRad);
    const y1 = cy + r * Math.sin(startRad);
    const x2 = cx + r * Math.cos(endRad);
    const y2 = cy + r * Math.sin(endRad);
    const x1in = cx + rInner * Math.cos(startRad);
    const y1in = cy + rInner * Math.sin(startRad);
    const x2in = cx + rInner * Math.cos(endRad);
    const y2in = cy + rInner * Math.sin(endRad);
    // Fatias zeradas não são desenhadas; continuam na legenda.
    if (fracao <= 0) return null;
    const pctItem = d.percentual ?? (total > 0 ? fracao * 100 : 0);
    const absoluto = d.exibicao ?? d.valor;
    const titulo = `${d.nome}: ${formatar(absoluto)} (${formatarPct(pctItem)})`;
    // Um arco de 360° tem início e fim no mesmo ponto e não é renderizado pelo SVG.
    // Para 100% (galpão cheio ou vazio) desenhamos um anel completo.
    if (fracao >= 1 - 1e-9) {
      return (
        <circle
          key={`${d.nome}-${indice}`}
          cx={cx}
          cy={cy}
          r={(r + rInner) / 2}
          fill="none"
          stroke={d.cor || "var(--marca)"}
          strokeWidth={r - rInner}
        >
          <title>{titulo}</title>
        </circle>
      );
    }
    return (
      <path
        key={`${d.nome}-${indice}`}
        d={`M ${x1in} ${y1in} L ${x1} ${y1} A ${r} ${r} 0 ${grandeArco} 1 ${x2} ${y2} L ${x2in} ${y2in} A ${rInner} ${rInner} 0 ${grandeArco} 0 ${x1in} ${y1in} Z`}
        fill={d.cor || "var(--marca)"}
        stroke="var(--branco)"
        strokeWidth={1.5}
      >
        <title>{titulo}</title>
      </path>
    );
  });

  return (
    <div>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 24,
          padding: "4px 8px 14px",
          flexWrap: "wrap",
        }}
      >
        <svg
          width={tamanho}
          height={tamanho}
          viewBox={`0 0 ${tamanho} ${tamanho}`}
          role="img"
          aria-label="Gráfico donut"
        >
          <circle cx={cx} cy={cy} r={r} fill="var(--cinza-fundo-2)" />
          {arcos}
          <circle cx={cx} cy={cy} r={rInner} fill="var(--branco)" />
          {percentualCentral !== undefined && (
            <>
              <text
                x={cx}
                y={cy - 2}
                textAnchor="middle"
                dominantBaseline="middle"
                style={{ fontSize: tamanho * 0.12, fontWeight: 800, fill: "var(--grafite)" }}
              >
                {formatarPct(percentualCentral)}
              </text>
              <text
                x={cx}
                y={cy + tamanho * 0.1}
                textAnchor="middle"
                dominantBaseline="middle"
                style={{ fontSize: tamanho * 0.052, fontWeight: 700, fill: "var(--cinza-suave)" }}
              >
                {rotuloCentral || ""}
              </text>
            </>
          )}
        </svg>
        {(centroValor || centroRotulo) && percentualCentral === undefined && (
          <div style={{ textAlign: "center", minWidth: 110 }}>
            {centroValor && (
              <div style={{ fontSize: 20, fontWeight: 800, color: "var(--grafite)" }}>
                {centroValor}
              </div>
            )}
            {centroRotulo && (
              <div style={{ fontSize: 11, color: "var(--cinza-suave)" }}>{centroRotulo}</div>
            )}
          </div>
        )}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
        {dados.map((d, indice) => {
          const pctItem = d.percentual ?? (total > 0 ? (d.valor / total) * 100 : 0);
          return (
            <div
              key={`${d.nome}-legenda-${indice}`}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "3px 6px",
                borderRadius: 6,
                background: "var(--cinza-fundo)",
              }}
            >
              <span
                style={{
                  width: 12,
                  height: 12,
                  borderRadius: 3,
                  background: d.cor || "var(--marca)",
                  flex: "0 0 auto",
                }}
              />
              <span style={{ color: "var(--cinza-texto)", fontWeight: 600 }}>{d.nome}</span>
              <span
                style={{
                  marginLeft: "auto",
                  fontWeight: 800,
                  color: "var(--grafite)",
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {formatar(d.exibicao ?? d.valor)}
              </span>
              <span
                style={{
                  width: 58,
                  textAlign: "right",
                  fontWeight: 700,
                  color: "var(--cinza-suave)",
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {formatarPct(pctItem)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// Componente de gráfico de barras simples (SVG puro)
function BarrasChart({
  dados,
  cor = "var(--marca)",
}: {
  dados: { nome: string; valor: number }[];
  cor?: string;
}) {
  const maxValor = Math.max(...dados.map((d) => d.valor), 1);
  return (
    <div style={{ padding: 12 }}>
      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          gap: 10,
          height: 160,
          paddingBottom: 24,
        }}
      >
        {dados.map((d) => {
          const altura = (d.valor / maxValor) * 100;
          return (
            <div
              key={d.nome}
              title={`${d.nome}: ${d.valor.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}`}
              style={{
                display: "flex",
                flexDirection: "column-reverse",
                alignItems: "center",
                gap: 4,
                flex: 1,
                minWidth: 0,
              }}
            >
              <div
                style={{
                  width: "62%",
                  height: `${altura}%`,
                  background: cor,
                  borderRadius: "4px 4px 0 0",
                }}
              />
              <span
                style={{
                  fontSize: 10,
                  color: "var(--cinza-suave)",
                  writingMode: "vertical-rl",
                  textOrientation: "mixed",
                }}
              >
                {d.nome}
              </span>
              <span
                style={{
                  fontSize: 10,
                  fontWeight: 600,
                  color: "var(--grafite)",
                  whiteSpace: "nowrap",
                }}
              >
                {d.valor.toLocaleString("pt-BR", { minimumFractionDigits: 0 })}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

interface RankingItem {
  posicao: number;
  nome: string;
  quantidade_vendida: number;
  valor_total_vendido: number;
  percentual: number;
  percentual_quantidade: number;
  percentual_valor: number;
}

interface RankingMetrica {
  itens: RankingItem[];
  total: number;
  total_quantidade: number;
  total_valor: number;
  quantidade_itens: number;
}

interface RankingClassificacao {
  quantidade: RankingMetrica;
  valor: RankingMetrica;
}

interface RankingVendasCategorias {
  ativo: boolean;
  erro?: string | null;
  linhas: RankingClassificacao;
  grupos: RankingClassificacao;
}

function RankingVendasCard({
  titulo,
  subtitulo,
  classificacao,
  dados,
  erro,
  metrica,
}: {
  titulo: string;
  subtitulo: string;
  classificacao: "linhas" | "grupos";
  dados: RankingVendasCategorias | null;
  erro: string | null;
  metrica: "quantidade" | "valor";
}) {
  if (erro || !dados) {
    return (
      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">{titulo}</h3>
            <div className="cartao-subtitulo">{subtitulo}</div>
          </div>
        </div>
        <div style={{ padding: 16, color: "var(--cinza-suave)" }}>
          {erro ? "Sem dados de ranking disponíveis." : "Carregando ranking..."}
        </div>
      </div>
    );
  }

  if (!dados.ativo) {
    return (
      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">{titulo}</h3>
            <div className="cartao-subtitulo">{subtitulo}</div>
          </div>
        </div>
        <div style={{ padding: 16 }}>Sem dados de ranking disponiveis.</div>
      </div>
    );
  }

  const bloco = dados[classificacao];
  const metricaDados = bloco?.[metrica];
  const itens = metricaDados?.itens ?? [];
  const total =
    metrica === "quantidade"
      ? metricaDados?.total_quantidade ?? 0
      : metricaDados?.total_valor ?? 0;

  return (
    <div className="cartao">
      <div className="cartao-header">
        <div>
          <h3 className="cartao-titulo">{titulo}</h3>
          <div className="cartao-subtitulo">{subtitulo}</div>
        </div>
      </div>
      <div style={{ padding: 16 }}>
        {itens.length === 0 ? (
          <div>Sem registros.</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {itens.map((item) => {
              const valorExibido =
                metrica === "quantidade"
                  ? item.quantidade_vendida
                  : item.valor_total_vendido;
              const percentual = item.percentual;
              return (
                <div
                  key={`${item.posicao}-${item.nome}`}
                  className="ranking-row"
                  title={`Quantidade: ${formatarQuantidade(item.quantidade_vendida, 2)} | Valor: ${formatarMoeda(item.valor_total_vendido)}`}
                >
                  <span className="ranking-pos">{item.posicao}</span>
                  <div>
                    <div className="ranking-nome">{item.nome}</div>
                    <div className="ranking-bar-track">
                      <div
                        className="ranking-bar-fill"
                        style={{ width: `${Math.min(100, Math.max(0, percentual))}%` }}
                      />
                    </div>
                  </div>
                  <span className="ranking-valor">
                    {metrica === "quantidade"
                      ? formatarQuantidade(valorExibido, 2)
                      : formatarMoeda(valorExibido)}
                  </span>
                </div>
              );
            })}
            <div className="ranking-footer">
              Total:{" "}
              {metrica === "quantidade"
                ? formatarQuantidade(total, 2)
                : formatarMoeda(total)}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export const PaginaPainel: React.FC<Props> = ({ aoStatus }) => {
  const [dados, setDados] = useState<DadosPainel | null>(null);
  const [detalhe, setDetalhe] = useState<DetalheIndicador | null>(null);
  const [modalAbc, setModalAbc] = useState<{
    classe: string;
    nomes: string[];
    itens?: { codigo: string; descricao: string }[];
  } | null>(null);
  const [modoAnalise, setModoAnalise] = useState<"rop" | "consumo">("rop");
  const [ropData, setRopData] = useState<{
    ativo: boolean;
    produtos_abaixo: number;
    produtos_acima: number;
    deficit_total: number;
    rop_estimado: number;
    itens: Array<{codigo: string; descricao: string; estoque_atual: number; rop_calculado: number; abaixo_rop: boolean; acima_rop: boolean; deficit: number; status: string}>;
  } | null>(null);
  const [consumoData, setConsumoData] = useState<{
    ativo: boolean;
    media_diaria_geral: number;
    qtd_total_vendida: number;
    produtos_sem_historico: number;
    produtos_necessitam_reposicao: number;
    itens: Array<{codigo: string; descricao: string; qtd_vendida_trimestre: number; media_diaria: number; desvio_padrao: number; coeficiente_variacao: number; cobertura_dias: number; status: string}>;
  } | null>(null);
  const [rankingVendas, setRankingVendas] = useState<RankingVendasCategorias | null>(null);
  const [erroRankingVendas, setErroRankingVendas] = useState<string | null>(null);
  const [modoEscolhaOrigem, setModoEscolhaOrigem] = useState<boolean>(false);
  const [selecionadosOrigem, setSelecionadosOrigem] = useState<Set<string>>(new Set());
  const [salvandoCompra, setSalvandoCompra] = useState<boolean>(false);
  const [abaCompra, setAbaCompra] = useState<"sugeridos" | "confirmados">("sugeridos");

  const carregar = async (forcar = false) => {
    const [resPainel, resRanking] = await Promise.allSettled([
      chamar<DadosPainel>("painel", forcar ? { forcar: true } : {}),
      chamar<RankingVendasCategorias>("obter_ranking_vendas_categorias", {}),
    ]);
    if (resPainel.status === "fulfilled") {
      setDados(resPainel.value);
    } else {
      aoStatus((resPainel.reason as Error)?.message || "Erro ao carregar painel.");
    }
    if (resRanking.status === "fulfilled") {
      setRankingVendas(resRanking.value);
      setErroRankingVendas(null);
    } else {
      setRankingVendas(null);
      setErroRankingVendas(
        (resRanking.reason as Error)?.message || "Erro ao carregar ranking de vendas"
      );
    }
  };

  const carregarAnalise = async (novo: "rop" | "consumo") => {
    try {
      if (novo === "rop") {
        const r = await chamar<any>("rop_analise", {});
        setRopData({
          ativo: r.ativo,
          produtos_abaixo: r.produtos_abaixo,
          produtos_acima: r.produtos_acima,
          deficit_total: r.deficit_total,
          rop_estimado: r.rop_estimado,
          itens: (r.itens || []).map((i: any) => ({
            codigo: i.codigo,
            descricao: i.descricao || i.codigo,
            estoque_atual: i.estoque_atual,
            rop_calculado: i.rop_calculado,
            abaixo_rop: i.abaixo_rop,
            acima_rop: i.acima_rop,
            deficit: i.deficit,
            status: i.status,
          })),
        });
      } else {
        const c = await chamar<any>("consumo_analise", {});
        setConsumoData({
          ativo: c.ativo,
          media_diaria_geral: c.media_diaria_geral,
          qtd_total_vendida: c.qtd_total_vendida,
          produtos_sem_historico: c.produtos_sem_historico,
          produtos_necessitam_reposicao: c.produtos_necessitam_reposicao,
          itens: (c.itens || []).map((i: any) => ({
            codigo: i.codigo,
            descricao: i.descricao || i.codigo,
            qtd_vendida_trimestre: i.qtd_vendida_trimestre,
            media_diaria: i.media_diaria,
            desvio_padrao: i.desvio_padrao,
            coeficiente_variacao: i.coeficiente_variacao,
            cobertura_dias: i.cobertura_dias,
            status: i.status,
          })),
        });
      }
    } catch (e) {
      aoStatus((e as Error).message);
      if (novo === "rop") setRopData(null);
      else setConsumoData(null);
    }
  };

  useEffect(() => {
    carregar();
    carregarAnalise("rop");
  }, []);

  const trocarCriterioAbc = async (novo: "volume" | "valor") => {
    try {
      await chamar("definir_criterio_abc", { criterio: novo });
      invalidarCacheCliente();
      await Promise.all([carregar(true), carregarAnalise(modoAnalise)]);
      aoStatus(`Critério ABC alterado para ${novo === "volume" ? "Volume (unidades)" : "Valor (R$)"}`);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const trocarModoAnalise = async (novo: "rop" | "consumo") => {
    setModoAnalise(novo);
    await carregarAnalise(novo);
    aoStatus(
      `Análise alterada para ${novo === "rop" ? "Ponto de Ressuprimento" : "Média de Consumo"}`
    );
  };

  const abrirDetalhe = async (chave: string, emModoEscolha = false) => {
    try {
      const det = await chamar<DetalheIndicador>("detalhe_indicador", {
        chave,
        forcar: emModoEscolha,
      });
      setDetalhe(det);
      setModoEscolhaOrigem(emModoEscolha);
      setSelecionadosOrigem(new Set(det.selecionados || []));
      setAbaCompra("sugeridos");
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

  const exportarTabelaModal = async (
    titulo: string,
    cabecalhos: string[],
    linhas: Array<Array<{ t: string; v?: number | null }>>
  ) => {
    try {
      const res = await chamar<{ cancelado: boolean; caminho: string }>(
        "exportar_tabela_com_dialogo",
        { titulo, cabecalhos, linhas }
      );
      if (!res.cancelado) {
        aoStatus(`Planilha exportada: ${res.caminho}`);
      }
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const iniciarEscolhaNaOrigem = async (chaveOrigem: "itens_deficit" | "negativa") => {
    if (detalhe?.chave === chaveOrigem) {
      setSelecionadosOrigem(new Set(detalhe.selecionados || []));
      setModoEscolhaOrigem(true);
    } else {
      await abrirDetalhe(chaveOrigem, true);
    }
  };

  const alternarItemOrigem = useCallback((codigo: string) => {
    setSelecionadosOrigem((prev) => {
      const novo = new Set(prev);
      if (novo.has(codigo)) {
        novo.delete(codigo);
      } else {
        novo.add(codigo);
      }
      return novo;
    });
  }, []);

  const marcarVisiveisOrigem = useCallback((codigos: string[], marcar: boolean) => {
    setSelecionadosOrigem((prev) => {
      const novo = new Set(prev);
      for (const cod of codigos) {
        if (marcar) novo.add(cod);
        else novo.delete(cod);
      }
      return novo;
    });
  }, []);

  const chavesDestacadasDetalhe = useMemo(
    () => (detalhe?.selecionados && detalhe.selecionados.length > 0 ? new Set(detalhe.selecionados) : null),
    [detalhe?.selecionados]
  );

  const colunasModalAbc = useMemo(
    () => (modalAbc?.itens?.length ? ["SKU", "Produto"] : ["Produto"]),
    [modalAbc]
  );

  const linhasModalAbc = useMemo(
    () =>
      !modalAbc
        ? []
        : modalAbc.itens?.length
        ? modalAbc.itens.map((it) => [{ t: it.codigo }, { t: it.descricao }])
        : modalAbc.nomes.map((n) => [{ t: n }]),
    [modalAbc]
  );

  const itensRopAbaixo = useMemo(
    () => (ropData ? ropData.itens.filter((i) => i.abaixo_rop).slice(0, 10) : []),
    [ropData]
  );

  const itensConsumoInsuficiente = useMemo(
    () => (consumoData ? consumoData.itens.filter((i) => i.status === "insuficiente").slice(0, 10) : []),
    [consumoData]
  );

  const confirmarSelecaoParaCompraSugerida = async () => {
    if (!detalhe) return;
    setSalvandoCompra(true);
    try {
      const origem = detalhe.chave;
      const codigosSelecionados = Array.from(selecionadosOrigem);
      const codigosUniverso = detalhe.linhas.map((l) => l[0]?.t ?? "").filter(Boolean);
      await chamar("confirmar_selecao_origem_compra", {
        origem,
        codigos_selecionados: codigosSelecionados,
        codigos_universo: codigosUniverso,
      });
      invalidarCacheCliente();
      await carregar(true);
      // Navega automaticamente para a janela de Compra recomendada -> Fim
      const detCompra = await chamar<DetalheIndicador>("detalhe_indicador", {
        chave: "volumes_compra",
        forcar: true,
      });
      setModoEscolhaOrigem(false);
      setDetalhe(detCompra);
      setSelecionadosOrigem(new Set(detCompra.selecionados || []));
      aoStatus(
        `${codigosSelecionados.length} item(ns) confirmado(s) para Compra recomendada.`
      );
    } catch (e) {
      aoStatus((e as Error).message);
    } finally {
      setSalvandoCompra(false);
    }
  };

  const removerItemDeCompraSugerida = async (codigo: string) => {
    setSalvandoCompra(true);
    try {
      await chamar("remover_compra_sugerida", { codigo });
      invalidarCacheCliente();
      await carregar(true);
      const detCompra = await chamar<DetalheIndicador>("detalhe_indicador", {
        chave: "volumes_compra",
        forcar: true,
      });
      setDetalhe(detCompra);
      setSelecionadosOrigem(new Set(detCompra.selecionados || []));
      aoStatus(
        `SKU ${codigo} removido de Compra recomendada e devolvido para sua tabela de origem.`
      );
    } catch (e) {
      aoStatus((e as Error).message);
    } finally {
      setSalvandoCompra(false);
    }
  };

  const confirmarCompraSugerida = async (codigo: string) => {
    setSalvandoCompra(true);
    try {
      await chamar("confirmar_compra_sugerida", { codigo });
      invalidarCacheCliente();
      await carregar(true);
      const detCompra = await chamar<DetalheIndicador>("detalhe_indicador", {
        chave: "volumes_compra",
        forcar: true,
      });
      setDetalhe(detCompra);
      setSelecionadosOrigem(new Set(detCompra.selecionados || []));
      aoStatus(`Compra do SKU ${codigo} confirmada e movida para Compras Confirmadas.`);
    } catch (e) {
      aoStatus((e as Error).message);
    } finally {
      setSalvandoCompra(false);
    }
  };

  const cancelarCompraConfirmada = async (codigo: string) => {
    setSalvandoCompra(true);
    try {
      await chamar("cancelar_compra_confirmada", { codigo });
      invalidarCacheCliente();
      await carregar(true);
      const detCompra = await chamar<DetalheIndicador>("detalhe_indicador", {
        chave: "volumes_compra",
        forcar: true,
      });
      setDetalhe(detCompra);
      setSelecionadosOrigem(new Set(detCompra.selecionados || []));
      if ((detCompra.confirmados?.total || 0) === 0) {
        setAbaCompra("sugeridos");
      }
      aoStatus(`Compra do SKU ${codigo} cancelada e devolvida para Sugeridos.`);
    } catch (e) {
      aoStatus((e as Error).message);
    } finally {
      setSalvandoCompra(false);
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
        data-testid={`kpi-${ind.chave}`}>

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
            Unidade Analisada:
          </span>
          <button
            type="button"
            className={`btn ${criterioAtivo === "volume" ? "btn-primario" : ""}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            onClick={() => trocarCriterioAbc("volume")}
            data-testid="seletor-abc-volume"
          >
            Volume
          </button>
          <button
            type="button"
            className={`btn ${criterioAtivo === "valor" ? "btn-primario" : ""}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            onClick={() => trocarCriterioAbc("valor")}
            data-testid="seletor-abc-valor"
          >
            Valor
          </button>
        </div>
      </div>

      {/* Seção de Análise Ativa (ROP ou Consumo) */}
      {modoAnalise === "rop" && ropData && (
        <div className="cartao" style={{ marginTop: 16 }}>
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Análise: Ponto de Ressuprimento (ROP)</h3>
              <div className="cartao-subtitulo">
                ROP médio: {formatarQuantidade(ropData.rop_estimado, 2)} •
                {ropData.produtos_abaixo} abaixo • {ropData.produtos_acima} acima
              </div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className={`ranking-toggle ${(modoAnalise as string) === "rop" ? "ativo" : ""}`}
                onClick={() => trocarModoAnalise("rop")}
                title="Ponto de Ressuprimento"
              >
                Ponto de Ressuprimento
              </button>
              <button
                type="button"
                className={`ranking-toggle ${(modoAnalise as string) === "consumo" ? "ativo" : ""}`}
                onClick={() => trocarModoAnalise("consumo")}
                title="Média de Consumo"
              >
                Média de Consumo
              </button>
            </div>
          </div>
          <div style={{ padding: 12 }}>
            <div style={{ display: "flex", gap: 12, marginBottom: 12, flexWrap: "wrap" }}>
              <div style={{ flex: 1, minWidth: 140, padding: 10, background: "var(--cinza-fundo)", borderRadius: 6, border: "1px solid var(--cinza-borda)" }}>
                <div style={{ fontSize: 11, color: "var(--cinza-suave)", fontWeight: 600, textTransform: "uppercase" }}>Abaixo ROP</div>
                <div style={{ fontSize: 20, fontWeight: 800, color: "var(--vermelho)" }}>{ropData.produtos_abaixo}</div>
              </div>
              <div style={{ flex: 1, minWidth: 140, padding: 10, background: "var(--cinza-fundo)", borderRadius: 6, border: "1px solid var(--cinza-borda)" }}>
                <div style={{ fontSize: 11, color: "var(--cinza-suave)", fontWeight: 600, textTransform: "uppercase" }}>Acima ROP</div>
                <div style={{ fontSize: 20, fontWeight: 800, color: "var(--verde)" }}>{ropData.produtos_acima}</div>
              </div>
              <div style={{ flex: 1, minWidth: 140, padding: 10, background: "var(--cinza-fundo)", borderRadius: 6, border: "1px solid var(--cinza-borda)" }}>
                <div style={{ fontSize: 11, color: "var(--cinza-suave)", fontWeight: 600, textTransform: "uppercase" }}>Déficit Total</div>
                <div style={{ fontSize: 20, fontWeight: 800, color: "var(--marca-escura)" }}>{formatarQuantidade(ropData.deficit_total, 2)}</div>
              </div>
            </div>
            <div>
              <table style={{ width: "100%", fontSize: 12, borderCollapse: "collapse" }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid var(--cinza-borda-forte)" }}>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600 }}>SKU</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600 }}>Descrição</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>Estoque Atual</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>ROP</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>Déficit</th>
                  </tr>
                </thead>
                <tbody>
                  {itensRopAbaixo.map((i) => (
                    <tr key={i.codigo} style={{ borderBottom: "1px solid #F0EBE4" }}>
                      <td style={{ padding: 4, fontWeight: 600 }}>{i.codigo}</td>
                      <td style={{ padding: 4 }}>{i.descricao}</td>
                      <td style={{ padding: 4, textAlign: "right" }}>{formatarQuantidade(i.estoque_atual, 2)}</td>
                      <td style={{ padding: 4, textAlign: "right" }}>{formatarQuantidade(i.rop_calculado, 2)}</td>
                      <td style={{ padding: 4, textAlign: "right", color: "var(--vermelho)", fontWeight: 600 }}>{formatarQuantidade(i.deficit, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {modoAnalise === "consumo" && consumoData && (
        <div className="cartao" style={{ marginTop: 16 }}>
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Análise: Média de Consumo</h3>
              <div className="cartao-subtitulo">
                Média diária: {Math.ceil(consumoData.media_diaria_geral).toLocaleString("pt-BR")} un/dia •
                Total trimestre: {formatarQuantidade(consumoData.qtd_total_vendida, 2)}
              </div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className={`ranking-toggle ${(modoAnalise as string) === "rop" ? "ativo" : ""}`}
                onClick={() => trocarModoAnalise("rop")}
                title="Ponto de Ressuprimento"
              >
                Ponto de Ressuprimento
              </button>
              <button
                type="button"
                className={`ranking-toggle ${(modoAnalise as string) === "consumo" ? "ativo" : ""}`}
                onClick={() => trocarModoAnalise("consumo")}
                title="Média de Consumo"
              >
                Média de Consumo
              </button>
            </div>
          </div>
          <div style={{ padding: 12 }}>
            <div style={{ display: "flex", gap: 12, marginBottom: 12, flexWrap: "wrap" }}>
              <div style={{ flex: 1, minWidth: 140, padding: 10, background: "var(--cinza-fundo)", borderRadius: 6, border: "1px solid var(--cinza-borda)" }}>
                <div style={{ fontSize: 11, color: "var(--cinza-suave)", fontWeight: 600, textTransform: "uppercase" }}>Média Diária</div>
                <div style={{ fontSize: 20, fontWeight: 800, color: "var(--marca-escura)" }}>{Math.ceil(consumoData.media_diaria_geral).toLocaleString("pt-BR")}</div>
              </div>
              <div style={{ flex: 1, minWidth: 140, padding: 10, background: "var(--cinza-fundo)", borderRadius: 6, border: "1px solid var(--cinza-borda)" }}>
                <div style={{ fontSize: 11, color: "var(--cinza-suave)", fontWeight: 600, textTransform: "uppercase" }}>Sem Histórico</div>
                <div style={{ fontSize: 20, fontWeight: 800, color: "var(--vermelho)" }}>{consumoData.produtos_sem_historico}</div>
              </div>
              <div style={{ flex: 1, minWidth: 140, padding: 10, background: "var(--cinza-fundo)", borderRadius: 6, border: "1px solid var(--cinza-borda)" }}>
                <div style={{ fontSize: 11, color: "var(--cinza-suave)", fontWeight: 600, textTransform: "uppercase" }}>Reposição Necessária</div>
                <div style={{ fontSize: 20, fontWeight: 800, color: "var(--marca-escura)" }}>{consumoData.produtos_necessitam_reposicao}</div>
              </div>
            </div>
            <div>
              <table style={{ width: "100%", fontSize: 12, borderCollapse: "collapse" }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid var(--cinza-borda-forte)" }}>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600 }}>SKU</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600 }}>Descrição</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>Venda Trim.</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>Média/Dia</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>CV %</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600, textAlign: "right" }}>Cobertura (dias)</th>
                    <th style={{ padding: 6, color: "var(--cinza-suave)", fontWeight: 600 }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {itensConsumoInsuficiente.map((i) => (
                    <tr key={i.codigo} style={{ borderBottom: "1px solid #F0EBE4" }}>
                      <td style={{ padding: 4, fontWeight: 600 }}>{i.codigo}</td>
                      <td style={{ padding: 4 }}>{i.descricao}</td>
                      <td style={{ padding: 4, textAlign: "right" }}>{formatarQuantidade(i.qtd_vendida_trimestre, 2)}</td>
                      <td style={{ padding: 4, textAlign: "right" }}>{Math.ceil(i.media_diaria).toLocaleString("pt-BR")}</td>
                      <td style={{ padding: 4, textAlign: "right" }}>{i.coeficiente_variacao.toFixed(1)}%</td>
                      <td style={{ padding: 4, textAlign: "right" }}>{i.cobertura_dias.toFixed(1)}</td>
                      <td style={{ padding: 4, color: "var(--vermelho)", fontWeight: 600 }}>Insuficiente</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* 7 indicadores: 2 destaques no topo (50/50) + 2 fileiras (3 + 2) */}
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

      {/* Gráficos: Ocupação, Classificação ABC, Top 10 e Vendas por Linha/Grupo */}
      <div className="graficos-grid">
        {/* Ocupação física do galpão (donut) — fonte única da informação */}
        <div className="cartao" data-testid="grafico-ocupacao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Ocupação do Galpão</h3>
              <div className="cartao-subtitulo">
                Capacidade física: {formatarPaletes(dados.ocupacao_galpao.capacidade_piso)} piso +{" "}
                {formatarPaletes(dados.ocupacao_galpao.capacidade_gondolas)} gôndolas ={" "}
                {formatarPaletes(dados.ocupacao_galpao.capacidade_total)} paletes
              </div>
            </div>
          </div>
          {!dados.ocupacao_galpao.ativo ? (
            <div
              style={{
                padding: 48,
                textAlign: "center",
                color: "var(--cinza-suave)",
                fontWeight: 600,
              }}
            >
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
                    // O valor bruto pode ser negativo em dados inválidos; o gráfico
                    // nunca exibe negativo (a inconsistência aparece no alerta).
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
              />
              <div
                style={{
                  marginTop: 10,
                  paddingTop: 10,
                  borderTop: "1px solid var(--cinza-borda)",
                  display: "flex",
                  justifyContent: "space-between",
                  fontSize: 12,
                  color: "var(--cinza-suave)",
                  fontWeight: 600,
                }}
              >
                <span>Capacidade total</span>
                <span style={{ color: "var(--grafite)", fontWeight: 800 }}>
                  {formatarPaletes(dados.ocupacao_galpao.capacidade_total)} paletes
                </span>
              </div>
            </div>
          )}
        </div>

        {/* ABC */}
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

      </div>

      <div className="top10-grid">
        {/* Top 10 Vendas */}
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

        {/* Ranking de Vendas por Grupo (Top 10) */}
        <RankingVendasCard
          titulo="Ranking de Vendas por Grupo"
          subtitulo="Top 10 - faturamento trimestre 2026"
          classificacao="grupos"
          dados={rankingVendas}
          erro={erroRankingVendas}
          metrica={criterioAtivo === "valor" ? "valor" : "quantidade"}
        />

        {/* Ranking de Vendas por Linha (Top 10) */}
        <RankingVendasCard
          titulo="Ranking de Vendas por Linha"
          subtitulo="Top 10 - faturamento trimestre 2026"
          classificacao="linhas"
          dados={rankingVendas}
          erro={erroRankingVendas}
          metrica={criterioAtivo === "valor" ? "valor" : "quantidade"}
        />
      </div>

      {/* Modal de Detalhe do Indicador */}
      {detalhe && (
        <div className="modal-backdrop modal-scroll-pagina" onClick={() => setDetalhe(null)}>
          <div className="modal-card modal-detalhe" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h3 className="cartao-titulo">
                  {detalhe.titulo}
                  {modoEscolhaOrigem && " — Escolher itens para Compra recomendada"}
                </h3>
                <div className="cartao-subtitulo">
                  {detalhe.linhas.length} registro(s) encontrado(s)
                  {modoEscolhaOrigem
                    ? ` • ${selecionadosOrigem.size} marcado(s) para Compra recomendada`
                    : detalhe.selecionados && detalhe.selecionados.length > 0
                    ? ` • ${detalhe.selecionados.length} destacado(s) em Compra recomendada`
                    : ""}
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                {detalhe.chave === "volumes_compra" && (
                  <>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => iniciarEscolhaNaOrigem("itens_deficit")}
                      data-testid="btn-escolher-itens-compra"
                      title="Abre a janela de Itens com déficit para marcar os itens que vão para Compra recomendada"
                    >
                      <ListPlus size={16} /> Escolher com déficit…
                    </button>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => iniciarEscolhaNaOrigem("negativa")}
                      data-testid="btn-escolher-itens-negativo"
                      title="Abre a janela de Disponibilidade negativa para marcar os itens que vão para Compra recomendada"
                    >
                      <ListPlus size={16} /> Escolher com negativo…
                    </button>
                  </>
                )}

                {(detalhe.chave === "itens_deficit" || detalhe.chave === "negativa") &&
                  !modoEscolhaOrigem && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() =>
                        iniciarEscolhaNaOrigem(detalhe.chave as "itens_deficit" | "negativa")
                      }
                      data-testid="btn-escolher-para-compra"
                      title="Habilita as caixinhas para escolher quais itens desta tabela vão para Compra recomendada"
                    >
                      <ListPlus size={16} /> Escolher para Compra sugerida…
                    </button>
                  )}

                {(detalhe.chave === "itens_deficit" || detalhe.chave === "negativa") &&
                  modoEscolhaOrigem && (
                    <>
                      <button
                        type="button"
                        className="btn btn-primario"
                        onClick={confirmarSelecaoParaCompraSugerida}
                        disabled={salvandoCompra}
                        data-testid="btn-confirmar-compra-sugerida"
                      >
                        <Check size={16} /> Confirmar para Compra sugerida ({selecionadosOrigem.size})
                      </button>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => setModoEscolhaOrigem(false)}
                      >
                        Cancelar seleção
                      </button>
                    </>
                  )}

                <button
                  type="button"
                  className="btn btn-primario"
                  onClick={() => {
                    const emConfirmados =
                      detalhe.chave === "volumes_compra" &&
                      abaCompra === "confirmados" &&
                      (detalhe.confirmados?.total || 0) > 0;
                    if (emConfirmados && detalhe.confirmados) {
                      exportarTabelaModal(
                        "Compras Confirmadas",
                        detalhe.confirmados.colunas,
                        detalhe.confirmados.linhas
                      );
                    } else {
                      exportarTabelaModal(detalhe.titulo, detalhe.colunas, detalhe.linhas);
                    }
                  }}
                  disabled={
                    detalhe.chave === "volumes_compra" && abaCompra === "confirmados"
                      ? (detalhe.confirmados?.linhas.length || 0) === 0
                      : detalhe.linhas.length === 0
                  }
                  data-testid="btn-exportar-detalhe"
                >
                  <Download size={16} /> Exportar planilha…
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setModoEscolhaOrigem(false);
                    setDetalhe(null);
                  }}
                >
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
                }}
              >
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

                {detalhe.resumo && detalhe.resumo.length > 0 && (
                  <div
                    className="resumo-chips"
                    style={{ flex: 1, minWidth: 320 }}
                    data-testid="detalhe-resumo-chips"
                  >
                    {detalhe.resumo.map((item, idx) => (
                      <div className="resumo-chip" key={idx}>
                        <div className="resumo-chip-rotulo">{item.rotulo}</div>
                        <div className="resumo-chip-valor">{item.valor}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div className="alerta-box">
                {modoEscolhaOrigem
                  ? "Marque nas caixinhas abaixo os produtos que devem ir para Compra recomendada e clique em 'Confirmar para Compra sugerida'."
                  : detalhe.chave === "volumes_compra" &&
                    abaCompra === "confirmados" &&
                    (detalhe.confirmados?.total || 0) > 0
                  ? "Histórico de itens cuja compra sugerida já foi aprovada e registrada como concluída."
                  : detalhe.criterio}
              </div>

              {/* Aba condicional Compras Confirmadas (só aparece quando há >= 1 item confirmado) */}
              {detalhe.chave === "volumes_compra" && (detalhe.confirmados?.total || 0) > 0 && (
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    borderBottom: "1px solid var(--cinza-borda)",
                    paddingBottom: 10,
                  }}
                  role="tablist"
                  data-testid="abas-compra-detalhe"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={abaCompra === "sugeridos"}
                    className={`btn ${abaCompra === "sugeridos" ? "btn-primario" : ""}`}
                    onClick={() => setAbaCompra("sugeridos")}
                    data-testid="aba-compras-sugeridos"
                  >
                    Sugeridos ({detalhe.linhas.length})
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={abaCompra === "confirmados"}
                    className={`btn ${abaCompra === "confirmados" ? "btn-primario" : ""}`}
                    onClick={() => setAbaCompra("confirmados")}
                    data-testid="aba-compras-confirmadas"
                  >
                    <Check size={15} /> Compras Confirmadas ({detalhe.confirmados?.total || 0})
                  </button>
                </div>
              )}

              {detalhe.chave === "volumes_compra" &&
              abaCompra === "confirmados" &&
              detalhe.confirmados &&
              detalhe.confirmados.total > 0 ? (
                <>
                  {detalhe.confirmados.resumo && detalhe.confirmados.resumo.length > 0 && (
                    <div className="resumo-chips" data-testid="confirmados-resumo-chips">
                      {detalhe.confirmados.resumo.map((item, idx) => (
                        <div className="resumo-chip" key={idx}>
                          <div className="resumo-chip-rotulo">{item.rotulo}</div>
                          <div className="resumo-chip-valor">{item.valor}</div>
                        </div>
                      ))}
                    </div>
                  )}
                  <DataTable
                    colunas={detalhe.confirmados.colunas}
                    linhas={detalhe.confirmados.linhas}
                    mostrarBuscaInterna
                    placeholderBusca="Pesquisar nas compras confirmadas…"
                    alturaMax={540}
                    tamanhoPagina={100}
                    vazioTexto="Nenhuma compra confirmada ainda."
                    rotuloAcaoLinha="Cancelar compra"
                    aoAcaoLinha={(cod) => cancelarCompraConfirmada(cod)}
                    desabilitarAcoesLinha={salvandoCompra}
                  />
                </>
              ) : (
                <DataTable
                  colunas={detalhe.colunas}
                  linhas={detalhe.linhas}
                  mostrarBuscaInterna
                  placeholderBusca="Pesquisar nos registros…"
                  alturaMax={540}
                  tamanhoPagina={100}
                  vazioTexto="Nenhum registro para este indicador."
                  chavesDestacadas={chavesDestacadasDetalhe}
                  modoSelecaoMultipla={
                    modoEscolhaOrigem &&
                    (detalhe.chave === "itens_deficit" || detalhe.chave === "negativa")
                  }
                  selecionadosMultiplos={selecionadosOrigem}
                  aoAlternarSelecao={alternarItemOrigem}
                  aoMarcarVisiveis={marcarVisiveisOrigem}
                  rotuloColunaSelecao="Sugerir"
                  rotuloConfirmarLinha={
                    detalhe.chave === "volumes_compra" ? "Confirmar Compra" : undefined
                  }
                  aoConfirmarLinha={
                    detalhe.chave === "volumes_compra"
                      ? (cod) => confirmarCompraSugerida(cod)
                      : undefined
                  }
                  rotuloAcaoLinha={
                    detalhe.chave === "volumes_compra" ? "Remover sugerido" : undefined
                  }
                  aoAcaoLinha={
                    detalhe.chave === "volumes_compra"
                      ? (cod) => removerItemDeCompraSugerida(cod)
                      : undefined
                  }
                  desabilitarAcoesLinha={salvandoCompra}
                />
              )}
            </div>
          </div>
        </div>
      )}

      {/* Modal da Categoria ABC */}
      {modalAbc && (
        <div className="modal-backdrop modal-scroll-pagina" onClick={() => setModalAbc(null)}>
          <div className="modal-card pequeno modal-detalhe" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h3 className="cartao-titulo">
                  Produtos da categoria {modalAbc.classe} ({criterioAtivo === "valor" ? "Valor" : "Volume"})
                </h3>
                <div className="cartao-subtitulo">{modalAbc.nomes.length} produto(s)</div>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <button
                  type="button"
                  className="btn btn-primario"
                  onClick={() =>
                    exportarTabelaModal(
                      `Categoria ABC ${modalAbc.classe}`,
                      modalAbc.itens?.length ? ["SKU", "Produto"] : ["Produto"],
                      modalAbc.itens?.length
                        ? modalAbc.itens.map((it) => [{ t: it.codigo }, { t: it.descricao }])
                        : modalAbc.nomes.map((n) => [{ t: n }])
                    )
                  }
                  disabled={modalAbc.nomes.length === 0}
                  data-testid="btn-exportar-abc"
                >
                  <Download size={16} /> Exportar planilha…
                </button>
                <button type="button" className="btn" onClick={() => setModalAbc(null)}>
                  <X size={16} /> Fechar
                </button>
              </div>
            </div>
            <div className="modal-body">
              <DataTable
                colunas={colunasModalAbc}
                linhas={linhasModalAbc}
                mostrarBuscaInterna
                placeholderBusca="Filtrar SKU ou produto…"
                alturaMax={540}
                tamanhoPagina={100}
                vazioTexto="Nenhum produto nesta categoria."
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export { DonutChart, BarrasChart };