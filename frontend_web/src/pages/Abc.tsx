import { useState } from "react";
import { chamar } from "../api/client";
import { DonutChart } from "../components/DonutChart";
import { Tabela } from "../components/Tabela";

export default function AbcPage({ criterioAtivo }: { criterioAtivo: "volume" | "valor" }) {
  const [categoria, setCategoria] = useState<string>("A");
  const [modal, setModal] = useState<{ classe: string; itens: Array<{ codigo: string; descricao: string; percentual: number; acumulado: number }> } | null>(null);

  const trocarClasse = async (classe: string) => {
    setCategoria(classe);
    try {
      const cat = await chamar("categoria_abc", { classe, criterio: criterioAtivo });
      setModal({
        classe: cat.classe,
        itens: (cat.itens || []).map((it: any) => ({
          codigo: it.codigo,
          descricao: it.descricao,
          percentual: it.percentual || 0,
          acumulado: it.acumulado || 0,
        })),
      });
    } catch (e: any) {
      setModal(null);
    }
  };

  return (
    <div className="page-content">
      <div className="faixa-atualizacao">
        <div className="faixa-bloco">
          <span className="faixa-rotulo">Curva ABC — {criterioAtivo === "valor" ? "por Valor" : "por Volume"}</span>
          <span className="faixa-valor">Limites: A ≤ 80% • B ≤ 95% • C &gt; 95%</span>
        </div>
      </div>

      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Distribuição ABC</h3>
              <div className="cartao-subtitulo">Clique em uma classe para ver os SKUs</div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 12, justifyContent: "center", marginBottom: 16 }}>
            {["A", "B", "C"].map((c) => (
              <button
                key={c}
                className={`btn-classe ${categoria === c ? "ativo" : ""}`}
                onClick={() => trocarClasse(c)}
              >
                Classe {c}
              </button>
            ))}
          </div>
          {modal && (
            <DonutChart
              titulo={`Classe ${modal.classe} — ${modal.itens.length} SKU${modal.itens.length > 1 ? "s" : ""}`}
              dados={modal.itens.map((d) => ({ nome: d.codigo, valor: d.percentual }))}
              totalLabel="Total da classe (%)"
              totalValor="100,00"
            />
          )}
        </div>

        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">SKUs da Classe {modal ? modal.classe : categoria}</h3>
            </div>
          </div>
          {modal ? (
            <Tabela
              colunas={["SKU", "Descrição", "Percentual", "Acumulado"]}
              linhas={modal.itens.map((d) => [
                { t: d.codigo },
                { t: d.descricao },
                { t: d.percentual.toFixed(2), v: d.percentual },
                { t: d.acumulado.toFixed(2), v: d.acumulado },
              ])}
              alturaMax={350}
            />
          ) : (
            <div style={{ padding: 40, textAlign: "center", color: "#8C8377" }}>Selecione uma classe</div>
          )}
        </div>
      </div>
    </div>
  );
}