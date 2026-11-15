import { Gauge, Layers, Boxes, AlertTriangle, Warehouse, ShoppingCart, TrendingUp, ArrowUpRight, ArrowDownRight, Package } from "lucide-react";
import type { IndicadorItem } from "../types";

const ICONES: Record<string, any> = {
  ocupacao: Gauge,
  pallets_ocupados: Layers,
  pallets_disponiveis: Package,
  venda: TrendingUp,
  excedente: Boxes,
  negativa: AlertTriangle,
  ocupacao_fisica: Warehouse,
  volumes_compra: ShoppingCart,
  mais_vendido: ArrowUpRight,
  menos_vendido: ArrowDownRight,
  produtos: Package,
};

const CORES: Record<string, { cor: string; fundo: string }> = {
  marca: { cor: "#ED9420", fundo: "#FDF2E2" },
  queimada: { cor: "#D97B2B", fundo: "#FDF2E2" },
  ambar: { cor: "#E0901F", fundo: "#FBF0DC" },
  alerta: { cor: "#E0901F", fundo: "#FBF0DC" },
  verde: { cor: "#2E9E6B", fundo: "#E7F6EE" },
  vermelho: { cor: "#D64541", fundo: "#FBEAE8" },
};

export function KpiCard({ ind }: { ind: IndicadorItem }) {
  const paleta = CORES[ind.tom] || CORES.marca;
  const Icone = ICONES[ind.chave] || Package;
  const pct = ind.fracao != null ? Math.min(Math.max(ind.fracao * 100, 0), 100) : null;

  return (
    <button
      type="button"
      className="kpi-card"
      style={{ borderLeft: `4px solid ${paleta.cor}` }}
      title={ind.valor_completo ? `${ind.valor_completo} — ${ind.dica}` : ind.dica}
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
          <div
            className="progress-bar"
            style={{ width: `${pct}%`, background: paleta.cor }}
          />
        </div>
      )}
      <div className="kpi-legenda">
        <span>{ind.legenda}</span>
        <span className="detalhar">Detalhar →</span>
      </div>
    </button>
  );
}