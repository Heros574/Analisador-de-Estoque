import { useState, useEffect } from "react";
import { chamar } from "../api/client";

export default function ConsumoPage() {
  const [dados, setDados] = useState<{ ativo: boolean; media_diaria_geral: number; qtd_total_vendida: number; produtos_sem_historico: number; produtos_necessitam_reposicao: number; itens: Array<{ codigo: string; descricao: string; qtd_vendida_trimestre: number; media_diaria: number; desvio_padrao: number; coeficiente_variacao: number; cobertura_dias: number; status: string }> } | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    chamar("consumo_analise")
      .then((r: any) => setDados(r))
      .catch((e: any) => setErro(e.message || "Erro ao carregar consumo"));
  }, []);

  if (erro) return <div className="erro">{erro}</div>;
  if (!dados) return <div>Carregando média de consumo…</div>;
  if (!dados.ativo) return <div>Dados de 2026 não disponíveis.</div>;

  const insuficientes = dados.itens.filter((i) => i.status === "insuficiente");

  return (
    <div className="page-content">
      <div className="faixa-atualizacao">
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Média Diária Geral</span>
          <span className="faixa-valor">{dados.media_diaria_geral.toFixed(4)} un/dia</span>
        </div>
        <div className="faixa-divisor" />
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Total Vendido (Trim.)</span>
          <span className="faixa-valor">{dados.qtd_total_vendida.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</span>
        </div>
        <div className="faixa-divisor" />
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Sem Histórico</span>
          <span className="faixa-valor">{dados.produtos_sem_historico}</span>
        </div>
      </div>

      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Produtos com Baixa Cobertura</h3>
              <div className="cartao-subtitulo">Estoque cobre menos de 50% da média diária</div>
            </div>
          </div>
          <div style={{ maxHeight: 400, overflow: "auto" }}>
            <table className="tabela-detalhe">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Venda Trim.</th>
                  <th>Média/Dia</th>
                  <th>CV %</th>
                  <th>Cobertura (dias)</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {insuficientes.slice(0, 20).map((i) => (
                  <tr key={i.codigo}>
                    <td className="col-chave">{i.codigo}</td>
                    <td className="numero">{i.qtd_vendida_trimestre.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</td>
                    <td className="numero">{i.media_diaria.toFixed(4)}</td>
                    <td className="numero">{i.coeficiente_variacao.toFixed(1)}%</td>
                    <td className="numero">{i.cobertura_dias.toFixed(1)}</td>
                    <td className="tom-perigo">Insuficiente</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Resumo de Consumo</h3>
            </div>
          </div>
          <div className="resumo-chips">
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Média Diária Geral</div>
              <div className="resumo-chip-valor">{dados.media_diaria_geral.toFixed(4)} un/dia</div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Total Vendido</div>
              <div className="resumo-chip-valor">{dados.qtd_total_vendida.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Sem Histórico</div>
              <div className="resumo-chip-valor">{dados.produtos_sem_historico}</div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Reposição Necessária</div>
              <div className="resumo-chip-valor" style={{ color: "#D64541" }}>{dados.produtos_necessitam_reposicao}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}