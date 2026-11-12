import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { chamar, invalidarCacheCliente, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";

export const PaginaGiro: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [colunas, setColunas] = useState<string[]>([]);
  const [linhas, setLinhas] = useState<Celula[][]>([]);
  const [abc, setAbc] = useState<{ A: number; B: number; C: number }>({ A: 0, B: 0, C: 0 });
  const [criterio, setCriterio] = useState<"volume" | "valor">("volume");
  const [modo2026, setModo2026] = useState<boolean>(false);

  const carregar = async (critOverride?: "volume" | "valor") => {
    try {
      const r = await chamar<{
        colunas: string[];
        linhas: Celula[][];
        abc: { A: number; B: number; C: number };
        criterio_abc?: "volume" | "valor";
        modo_2026?: boolean;
      }>("giro", critOverride ? { criterio_abc: critOverride } : {});
      setColunas(r.colunas);
      setLinhas(r.linhas);
      setAbc(r.abc);
      if (r.criterio_abc) setCriterio(r.criterio_abc);
      setModo2026(Boolean(r.modo_2026));
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const alternarCriterio = async (novo: "volume" | "valor") => {
    try {
      await chamar("definir_criterio_abc", { criterio: novo });
      invalidarCacheCliente();
      await carregar(novo);
      aoStatus(`Curva ABC exibida por ${novo === "volume" ? "Volume (unidades)" : "Valor financeiro (R$)"}`);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  return (
    <div className="page-stack">
      <div className="resumo-chips">
        <div className="resumo-chip">
          <div className="resumo-chip-rotulo">
            Classe A ({modo2026 ? "até 80% acum." : "até 50% acum."})
          </div>
          <div className="resumo-chip-valor" style={{ color: "var(--verde)" }}>
            {abc.A} produtos
          </div>
        </div>
        <div className="resumo-chip">
          <div className="resumo-chip-rotulo">
            Classe B ({modo2026 ? "80% a 95%" : "50% a 80%"})
          </div>
          <div className="resumo-chip-valor" style={{ color: "var(--ambar)" }}>
            {abc.B} produtos
          </div>
        </div>
        <div className="resumo-chip">
          <div className="resumo-chip-rotulo">
            Classe C ({modo2026 ? "acima de 95%" : "acima de 80%"})
          </div>
          <div className="resumo-chip-valor" style={{ color: "var(--vermelho)" }}>
            {abc.C} produtos
          </div>
        </div>
      </div>

      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">
              Classificação ABC — {criterio === "valor" ? "Por Valor (R$)" : "Por Volume (Padrão Operacional)"}
            </h3>
            <div className="cartao-subtitulo">
              {modo2026
                ? "Demanda oficial 2026 (01/08/2026 a 31/10/2026 — 92 dias, sem duplicidades e sem triangulares)"
                : "Ordenada por venda média mensal (ordem decrescente)"}
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button
              type="button"
              className={`btn ${criterio === "volume" ? "btn-primario" : ""}`}
              onClick={() => alternarCriterio("volume")}
            >
              ABC por Volume
            </button>
            <button
              type="button"
              className={`btn ${criterio === "valor" ? "btn-primario" : ""}`}
              onClick={() => alternarCriterio("valor")}
            >
              ABC por Valor (R$)
            </button>
            <button className="btn" onClick={() => carregar()}>
              <RefreshCw size={15} /> Recalcular
            </button>
          </div>
        </div>
        <DataTable
          colunas={colunas}
          linhas={linhas}
          mostrarBuscaInterna
          placeholderBusca="Filtrar código SKU, descrição, status ou classe…"
          alturaMax={540}
        />
      </div>
    </div>
  );
};
