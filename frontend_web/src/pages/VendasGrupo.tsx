import { useState, useEffect } from "react";
import { chamar } from "../api/client";
import { DonutChart } from "../components/DonutChart";

const fmtMoeda = (v: number) =>
  v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const fmtPct = (v: number) =>
  `${v.toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;

export default function VendasGrupoPage() {
  const [dados, setDados] = useState<{ ativo: boolean; itens: Array<{ nome: string; valor: number; percentual: number }>; total: number } | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    chamar("vendas_por_grupo")
      .then((r: any) => setDados(r))
      .catch((e: any) => setErro(e.message || "Erro ao carregar vendas por grupo"));
  }, []);

  if (erro) return <div className="erro">{erro}</div>;
  if (!dados) return <div>Carregando vendas por grupo…</div>;
  if (!dados.ativo) return <div>Dados de 2026 não disponíveis.</div>;

  return (
    <div className="page-content">
      <div className="faixa-atualizacao">
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Vendas por Grupo — Trimestre 2026</span>
          <span className="faixa-valor">Total: {fmtMoeda(dados.total)}</span>
        </div>
      </div>

      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Participação por Grupo</h3>
              <div className="cartao-subtitulo">Faturamento operacional de 2026</div>
            </div>
          </div>
          <DonutChart
            titulo="Vendas por Grupo de Produto"
            dados={dados.itens.map((d) => ({
              nome: d.nome,
              valor: d.valor,
              percentual: d.percentual,
            }))}
            totalLabel="Total vendido (R$)"
            totalValor={fmtMoeda(dados.total)}
            formatar={fmtMoeda}
          />
        </div>

        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Detalhamento</h3>
            </div>
          </div>
          <div style={{ maxHeight: 400, overflow: "auto" }}>
            <table className="tabela-detalhe">
              <thead>
                <tr>
                  <th>Grupo</th>
                  <th>Valor (R$)</th>
                  <th>%</th>
                </tr>
              </thead>
              <tbody>
                {dados.itens.map((d) => (
                  <tr key={d.nome}>
                    <td>{d.nome}</td>
                    <td className="numero">{d.valor.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</td>
                    <td className="numero">{fmtPct(d.percentual)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}