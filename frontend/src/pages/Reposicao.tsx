import React, { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { chamar, type TabelaDados } from "../api/ponte";
import { DataTable } from "../components/DataTable";

interface ResReposicao {
  linhas: TabelaDados;
  historico: TabelaDados;
  total: number;
  fora_das_contas: number;
}

export const PaginaReposicao: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [dados, setDados] = useState<ResReposicao | null>(null);

  const carregar = async () => {
    try {
      const r = await chamar<ResReposicao>("reposicao");
      setDados(r);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const exportar = async () => {
    try {
      const res = await chamar<{ cancelado: boolean; caminho: string }>(
        "exportar_com_dialogo",
        { tipo: "reposicao" }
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
          <button className="btn btn-primario" onClick={carregar}>
            <RefreshCw size={15} /> Calcular / Atualizar
          </button>
          <button className="btn" onClick={exportar}>
            <Download size={15} /> Exportar relatório…
          </button>
          {dados && (
            <span style={{ marginLeft: "auto", fontSize: 12.5, color: "var(--cinza-suave)" }}>
              {dados.total} linha(s) calculada(s)
              {dados.fora_das_contas > 0
                ? ` — ${dados.fora_das_contas} fora das contas (sem saldo e sem venda)`
                : ""}
            </span>
          )}
        </div>
      </div>

      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Linhas de reposição</h3>
            <div className="cartao-subtitulo">
              Cálculos conforme regras validadas da planilha
            </div>
          </div>
        </div>
        {dados && (
          <DataTable
            colunas={dados.linhas.colunas}
            linhas={dados.linhas.linhas}
            mostrarBuscaInterna
            placeholderBusca="Filtrar código, descrição, classe ou posição…"
            alturaMax={480}
          />
        )}
      </div>

      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Histórico de reposições registradas</h3>
          </div>
        </div>
        {dados && (
          <DataTable
            colunas={dados.historico.colunas}
            linhas={dados.historico.linhas}
            alturaMax={220}
            vazioTexto="Nenhuma reposição registrada no histórico."
          />
        )}
      </div>
    </div>
  );
};
