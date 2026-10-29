import React, { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { chamar, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";

interface ResPosicoes {
  colunas: string[];
  linhas: Celula[][];
  resumo: { rotulo: string; valor: string }[];
  projetado: boolean;
}

export const PaginaPosicoes: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [projetado, setProjetado] = useState(false);
  const [dados, setDados] = useState<ResPosicoes | null>(null);

  const carregar = async (proj: boolean) => {
    setProjetado(proj);
    try {
      const r = await chamar<ResPosicoes>("posicoes", { projetado: proj });
      setDados(r);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar(false);
  }, []);

  const exportar = async () => {
    try {
      const res = await chamar<{ cancelado: boolean; caminho: string }>(
        "exportar_com_dialogo",
        { tipo: projetado ? "consolidado_projetado" : "consolidado" }
      );
      if (!res.cancelado) aoStatus(`Exportado: ${res.caminho}`);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  return (
    <div className="page-stack">
      <div className="cartao" style={{ padding: "12px 16px" }}>
        <div className="toolbar">
          <button
            className={`btn ${!projetado ? "btn-primario" : ""}`}
            onClick={() => carregar(false)}
          >
            Consolidado Atual
          </button>
          <button
            className={`btn ${projetado ? "btn-primario" : ""}`}
            onClick={() => carregar(true)}
          >
            Consolidado Projetado
          </button>
          <button className="btn" onClick={exportar}>
            <Download size={15} /> Exportar…
          </button>
        </div>
      </div>

      {dados && (
        <>
          <div className="resumo-chips">
            {dados.resumo.map((c, idx) => (
              <div className="resumo-chip" key={idx}>
                <div className="resumo-chip-rotulo">{c.rotulo}</div>
                <div className="resumo-chip-valor">{c.valor}</div>
              </div>
            ))}
          </div>

          <div className="cartao">
            <div className="cartao-header">
              <div>
                <h3 className="cartao-titulo">Consolidação por posição</h3>
                <div className="cartao-subtitulo">
                  {projetado ? "Com pedidos confirmados" : "Uso atual do armazém"}
                </div>
              </div>
            </div>
            <DataTable
              colunas={dados.colunas}
              linhas={dados.linhas}
              mostrarBuscaInterna
              placeholderBusca="Filtrar posição…"
              alturaMax={520}
            />
          </div>
        </>
      )}
    </div>
  );
};
