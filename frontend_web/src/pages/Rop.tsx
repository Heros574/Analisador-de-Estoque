import { useState, useEffect } from "react";
import { chamar } from "../api/client";

export default function RopPage() {
  const [dados, setDados] = useState<{ ativo: boolean; produtos_abaixo: number; produtos_acima: number; deficit_total: number; rop_estimado: number; itens: Array<{ codigo: string; descricao: string; estoque_atual: number; rop_calculado: number; abaixo_rop: boolean; acima_rop: boolean; deficit: number; status: string }> } | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    chamar("rop_analise")
      .then((r: any) => setDados(r))
      .catch((e: any) => setErro(e.message || "Erro ao carregar ROP"));
  }, []);

  if (erro) return <div className="erro">{erro}</div>;
  if (!dados) return <div>Carregando ponto de ressuprimento…</div>;
  if (!dados.ativo) return <div>Dados de 2026 não disponíveis.</div>;

  const abaixo = dados.itens.filter((i) => i.status === "abaixo");

  return (
    <div className="page-content">
      <div className="faixa-atualizacao">
        <div className="faixa-bloco">
          <span className="faixa-rotulo">ROP Estimado</span>
          <span className="faixa-valor">{dados.rop_estimado.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</span>
        </div>
        <div className="faixa-divisor" />
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Produtos abaixo ROP</span>
          <span className="faixa-valor" style={{ color: "#D64541" }}>{dados.produtos_abaixo}</span>
        </div>
        <div className="faixa-divisor" />
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Déficit Total</span>
          <span className="faixa-valor">{dados.deficit_total.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</span>
        </div>
      </div>

      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Produtos Abaixo do ROP</h3>
              <div className="cartao-subtitulo">{abaixo.length} produto(s) precisam de reposição</div>
            </div>
          </div>
          <div style={{ maxHeight: 400, overflow: "auto" }}>
            <table className="tabela-detalhe">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Descrição</th>
                  <th>Estoque Atual</th>
                  <th>ROP</th>
                  <th>Déficit</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {abaixo.slice(0, 20).map((i) => (
                  <tr key={i.codigo}>
                    <td className="col-chave">{i.codigo}</td>
                    <td>{i.descricao}</td>
                    <td className="numero">{i.estoque_atual.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</td>
                    <td className="numero">{i.rop_calculado.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</td>
                    <td className="numero perigo">{i.deficit.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</td>
                    <td className="tom-perigo">Abaixo</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Resumo</h3>
            </div>
          </div>
          <div className="resumo-chips">
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Abaixo do ROP</div>
              <div className="resumo-chip-valor" style={{ color: "#D64541" }}>{dados.produtos_abaixo}</div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Acima do ROP</div>
              <div className="resumo-chip-valor" style={{ color: "#2E9E6B" }}>{dados.produtos_acima}</div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Déficit Total</div>
              <div className="resumo-chip-valor" style={{ color: "#ED9420" }}>{dados.deficit_total.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}