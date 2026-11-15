import { DonutChart } from "../components/DonutChart";
import type { DadosPainel } from "../types";

const fmtPaletes = (v: number) =>
  v.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 1 });

export default function OcupacaoPage({ dados }: { dados: DadosPainel }) {
  const ocupacao = dados.ocupacao_galpao;

  if (!ocupacao.ativo) {
    return (
      <div className="page-content">
        <div className="cartao" style={{ padding: 48, textAlign: "center", color: "#8C8377" }}>
          Sem dados de ocupação do galpão.
        </div>
      </div>
    );
  }

  return (
    <div className="page-content">
      <div className="faixa-atualizacao">
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Capacidade física do galpão</span>
          <span className="faixa-valor">{fmtPaletes(ocupacao.capacidade_total)} paletes</span>
        </div>
        <div className="faixa-divisor" />
        <div className="faixa-bloco">
          <span className="faixa-rotulo">
            {fmtPaletes(ocupacao.capacidade_piso)} piso +{" "}
            {fmtPaletes(ocupacao.capacidade_gondolas)} gôndolas
          </span>
        </div>
      </div>

      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Ocupação do Galpão</h3>
              <div className="cartao-subtitulo">Capacidade ocupada vs disponível</div>
            </div>
          </div>
          {ocupacao.inconsistente && (
            <div className="alerta-box perigo" style={{ margin: "0 16px 12px" }}>
              {ocupacao.mensagem}
            </div>
          )}
          <DonutChart
            dados={[
              {
                nome: "Ocupado",
                valor: ocupacao.ocupado_grafico,
                exibicao: Math.max(ocupacao.ocupado, 0),
                percentual: ocupacao.percentual_ocupado,
                cor: "#D97B2B",
              },
              {
                nome: "Disponível",
                valor: ocupacao.disponivel_grafico,
                exibicao: ocupacao.disponivel,
                percentual: ocupacao.percentual_disponivel,
                cor: "#2E9E6B",
              },
            ]}
            percentualCentral={ocupacao.percentual_ocupado}
            rotuloCentral="ocupado"
            totalLabel="Capacidade total"
            totalValor={`${fmtPaletes(ocupacao.capacidade_total)} paletes`}
          />
          <div className="resumo-chips">
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Ocupado</div>
              <div className="resumo-chip-valor" style={{ color: "#D97B2B" }}>
                {fmtPaletes(Math.max(ocupacao.ocupado, 0))} paletes
              </div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Disponível</div>
              <div className="resumo-chip-valor" style={{ color: "#2E9E6B" }}>
                {fmtPaletes(ocupacao.disponivel)} paletes
              </div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Ocupação</div>
              <div className="resumo-chip-valor" style={{ color: "#C8781A" }}>
                {ocupacao.percentual_ocupado.toLocaleString("pt-BR", {
                  minimumFractionDigits: 1,
                  maximumFractionDigits: 1,
                })}
                %
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
