import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

const CORES_PADRAO = ["#D97B2B", "#2E9E6B", "#ED9420", "#5B7A93", "#D64541", "#C8781A"];

interface FatiaDonut {
  nome: string;
  /** Valor usado para desenhar o arco (pode estar limitado à capacidade). */
  valor: number;
  /** Valor exibido em tooltip/legenda (pode ser o bruto, acima da capacidade). */
  exibicao?: number;
  /** Percentual exibido; quando omitido, é calculado sobre o total dos arcos. */
  percentual?: number;
  cor?: string;
}

interface DonutProps {
  titulo?: string;
  dados: FatiaDonut[];
  subtitulo?: string;
  totalLabel?: string;
  totalValor?: string | number;
  /** Percentual exibido no centro do donut (já calculado no backend). */
  percentualCentral?: number;
  rotuloCentral?: string;
  cores?: string[];
  altura?: number;
  mostrarRotulos?: boolean;
  mostrarLegenda?: boolean;
  /** Formatação dos valores absolutos (padrão: número com até 1 casa). */
  formatar?: (v: number) => string;
}

const fmtNumero = (v: number) =>
  v.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 1 });

const fmtPct = (v: number) =>
  `${v.toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;

export function DonutChart({
  titulo,
  dados,
  subtitulo,
  totalLabel,
  totalValor,
  percentualCentral,
  rotuloCentral,
  cores = CORES_PADRAO,
  altura = 260,
  mostrarRotulos,
  mostrarLegenda = true,
  formatar = fmtNumero,
}: DonutProps) {
  const total = dados.reduce((s, d) => s + d.valor, 0);
  const exibirRotulos = mostrarRotulos ?? dados.length <= 4;
  // Fatias zeradas não entram no desenho (evita rótulos sobrepostos no galpão vazio),
  // mas continuam na legenda com o valor absoluto e o percentual.
  const fatias = dados
    .map((d, index) => ({ ...d, cor: d.cor || cores[index % cores.length] }))
    .filter((d) => d.valor > 0);

  const renderTooltip = ({ active, payload }: any) => {
    const item = payload?.[0]?.payload;
    if (active && item) {
      const absoluto = item.exibicao ?? item.valor;
      const pct = item.percentual ?? (total > 0 ? (item.valor / total) * 100 : 0);
      return (
        <div className="tooltip">
          <div className="tooltip-nome">{item.nome}</div>
          <div className="tooltip-valor">
            {formatar(absoluto)} ({fmtPct(pct)})
          </div>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="donut-card">
      {(titulo || subtitulo) && (
        <div className="donut-header">
          {titulo && <h3 className="donut-titulo">{titulo}</h3>}
          {subtitulo && <div className="donut-subtitulo">{subtitulo}</div>}
        </div>
      )}
      <div className="donut-wrapper" style={{ position: "relative" }}>
        <ResponsiveContainer width="100%" height={altura}>
          <PieChart>
            <Tooltip content={renderTooltip} />
            <Pie
              data={fatias}
              dataKey="valor"
              nameKey="nome"
              cx="50%"
              cy="50%"
              innerRadius="58%"
              outerRadius="86%"
              fill="#8884d8"
              labelLine={false}
              label={
                exibirRotulos
                  ? ({ name, percent, payload }: any) =>
                      `${name}: ${fmtPct(
                        payload?.percentual ?? percent * 100
                      )}`
                  : false
              }
              stroke="#FFFFFF"
              strokeWidth={2}
            >
              {fatias.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={entry.cor} />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        {percentualCentral !== undefined && (
          <div className="donut-centro">
            <span className="donut-centro-valor">{fmtPct(percentualCentral)}</span>
            {rotuloCentral && (
              <span className="donut-centro-rotulo">{rotuloCentral}</span>
            )}
          </div>
        )}
      </div>
      {mostrarLegenda && (
        <div className="donut-legenda">
          {dados.map((d, index) => {
            const pct = d.percentual ?? (total > 0 ? (d.valor / total) * 100 : 0);
            return (
              <div className="donut-legenda-item" key={`legenda-${d.nome}-${index}`}>
                <span
                  className="donut-cor"
                  style={{ background: d.cor || cores[index % cores.length] }}
                />
                <span className="donut-nome">{d.nome}</span>
                <span className="donut-abs">{formatar(d.exibicao ?? d.valor)}</span>
                <span className="donut-pct">{fmtPct(pct)}</span>
              </div>
            );
          })}
        </div>
      )}
      {totalLabel && totalValor !== undefined && (
        <div className="donut-total">
          <span className="total-label">{totalLabel}</span>
          <span className="total-valor">{totalValor}</span>
        </div>
      )}
    </div>
  );
}
