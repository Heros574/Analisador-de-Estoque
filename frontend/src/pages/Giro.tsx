import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { chamar, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";

export const PaginaGiro: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [colunas, setColunas] = useState<string[]>([]);
  const [linhas, setLinhas] = useState<Celula[][]>([]);
  const [abc, setAbc] = useState<{ A: number; B: number; C: number }>({ A: 0, B: 0, C: 0 });

  const carregar = async () => {
    try {
      const r = await chamar<{
        colunas: string[];
        linhas: Celula[][];
        abc: { A: number; B: number; C: number };
      }>("giro");
      setColunas(r.colunas);
      setLinhas(r.linhas);
      setAbc(r.abc);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  return (
    <div className="page-stack">
      <div className="resumo-chips">
        <div className="resumo-chip">
          <div className="resumo-chip-rotulo">Classe A (até 50% acum.)</div>
          <div className="resumo-chip-valor" style={{ color: "var(--verde)" }}>
            {abc.A} produtos
          </div>
        </div>
        <div className="resumo-chip">
          <div className="resumo-chip-rotulo">Classe B (50% a 80%)</div>
          <div className="resumo-chip-valor" style={{ color: "var(--ambar)" }}>
            {abc.B} produtos
          </div>
        </div>
        <div className="resumo-chip">
          <div className="resumo-chip-rotulo">Classe C (acima de 80%)</div>
          <div className="resumo-chip-valor" style={{ color: "var(--vermelho)" }}>
            {abc.C} produtos
          </div>
        </div>
      </div>

      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Classificação ABC</h3>
            <div className="cartao-subtitulo">
              Ordenada por venda média mensal (ordem decrescente)
            </div>
          </div>
          <button className="btn" onClick={carregar}>
            <RefreshCw size={15} /> Recalcular
          </button>
        </div>
        <DataTable
          colunas={colunas}
          linhas={linhas}
          mostrarBuscaInterna
          placeholderBusca="Filtrar código, descrição ou classe…"
          alturaMax={540}
        />
      </div>
    </div>
  );
};
