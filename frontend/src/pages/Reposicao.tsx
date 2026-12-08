import React, { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { chamar, invalidarCacheCliente, type TabelaDados } from "../api/ponte";
import { DataTable } from "../components/DataTable";

interface ResReposicao {
  linhas: TabelaDados;
  historico: TabelaDados;
  total: number;
  fora_das_contas: number;
  criterio_abc?: "volume" | "valor";
  modo_2026?: boolean;
}

export const PaginaReposicao: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [dados, setDados] = useState<ResReposicao | null>(null);
  const [carregando, setCarregando] = useState<boolean>(false);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = async (critOverride?: "volume" | "valor", forcar = false) => {
    setCarregando(true);
    setErro(null);
    try {
      if (forcar) {
        invalidarCacheCliente();
      }
      const args: Record<string, unknown> = {};
      if (critOverride) args.criterio_abc = critOverride;
      if (forcar) args.forcar = true;
      const r = await chamar<ResReposicao>("reposicao", args);
      setDados(r);
      if (forcar) {
        aoStatus(`Reposição calculada: ${r.total} linha(s) analisada(s).`);
      }
    } catch (e) {
      const msg = (e as Error).message || "Erro ao calcular reposição.";
      setErro(msg);
      aoStatus(msg);
    } finally {
      setCarregando(false);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const alternarCriterio = async (novo: "volume" | "valor") => {
    try {
      await chamar("definir_criterio_abc", { criterio: novo });
      invalidarCacheCliente();
      await carregar(novo, false);
      aoStatus(`Critério ABC atualizado para ${novo === "volume" ? "Volume" : "Valor (R$)"}`);
    } catch (e) {
      const msg = (e as Error).message || "Erro ao atualizar critério ABC.";
      setErro(msg);
      aoStatus(msg);
    }
  };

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

  const criterioAtivo = dados?.criterio_abc || "volume";

  return (
    <div className="page-stack">
      <div className="cartao" style={{ padding: "12px 16px" }}>
        <div className="toolbar">
          <button
            type="button"
            className="btn btn-primario"
            disabled={carregando}
            onClick={() => carregar(undefined, true)}
          >
            <RefreshCw size={15} /> {carregando ? "Calculando…" : "Calcular / Atualizar"}
          </button>
          <button type="button" className="btn" disabled={carregando} onClick={exportar}>
            <Download size={15} /> Exportar relatório…
          </button>
          <div style={{ display: "flex", alignItems: "center", gap: 6, marginLeft: 12 }}>
            <span style={{ fontSize: 12, color: "var(--cinza-suave)", fontWeight: 600 }}>
              Classe ABC:
            </span>
            <button
              type="button"
              className={`btn ${criterioAtivo === "volume" ? "btn-primario" : ""}`}
              style={{ padding: "4px 10px", fontSize: 12 }}
              disabled={carregando}
              onClick={() => alternarCriterio("volume")}
            >
              Volume
            </button>
            <button
              type="button"
              className={`btn ${criterioAtivo === "valor" ? "btn-primario" : ""}`}
              style={{ padding: "4px 10px", fontSize: 12 }}
              disabled={carregando}
              onClick={() => alternarCriterio("valor")}
            >
              Valor (R$)
            </button>
          </div>
          {dados && (
            <span style={{ marginLeft: "auto", fontSize: 12.5, color: "var(--cinza-suave)" }}>
              {dados.total} linha(s) calculada(s)
              {dados.fora_das_contas > 0
                ? ` — ${dados.fora_das_contas} fora das contas (sem saldo/sem venda ou exportação)`
                : ""}
            </span>
          )}
        </div>
      </div>

      {erro && (
        <div
          className="cartao"
          style={{
            padding: "12px 16px",
            borderColor: "var(--vermelho)",
            background: "var(--vermelho-claro)",
            color: "var(--vermelho)",
            fontSize: 13,
            fontWeight: 600,
          }}
        >
          {erro}
        </div>
      )}

      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Linhas de reposição</h3>
            <div className="cartao-subtitulo">
              {dados?.modo_2026
                ? "Cálculo estatístico 2026 (L = 3 dias, NS = 95%, z = 1,645, ES = z·σ·√L, ROP = d̄·L + ES)"
                : "Cálculos conforme regras validadas da planilha"}
            </div>
          </div>
        </div>
        {!dados && carregando && (
          <div style={{ padding: "12px 4px", fontSize: 13, color: "var(--cinza-suave)" }}>
            Calculando linhas de reposição…
          </div>
        )}
        {dados && (
          <DataTable
            colunas={dados.linhas.colunas}
            linhas={dados.linhas.linhas}
            mostrarBuscaInterna
            placeholderBusca="Filtrar código SKU, descrição, classe, posição ou alerta…"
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
