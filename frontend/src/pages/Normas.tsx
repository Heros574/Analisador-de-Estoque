import React, { useEffect, useState } from "react";
import { Download, Save } from "lucide-react";
import { chamar, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";

export const PaginaNormas: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [colunas, setColunas] = useState<string[]>([]);
  const [linhas, setLinhas] = useState<Celula[][]>([]);
  const [codigo, setCodigo] = useState<string | null>(null);
  const [descricao, setDescricao] = useState("");
  const [usarPersonalizada, setUsarPersonalizada] = useState(false);
  const [valor, setValor] = useState(0);

  const carregar = async () => {
    try {
      const r = await chamar<{ colunas: string[]; linhas: Celula[][] }>("normas");
      setColunas(r.colunas);
      setLinhas(r.linhas);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const selecionar = async (cod: string) => {
    try {
      const n = await chamar<{
        codigo: string;
        descricao: string;
        usar_personalizada: boolean;
        norma_personalizada: number;
      }>("obter_norma", { codigo: cod });
      setCodigo(n.codigo);
      setDescricao(n.descricao);
      setUsarPersonalizada(n.usar_personalizada);
      setValor(n.norma_personalizada);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const salvar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!codigo) {
      aoStatus("Selecione um produto na tabela.");
      return;
    }
    try {
      await chamar("salvar_norma", {
        codigo,
        usar_personalizada: usarPersonalizada,
        valor,
      });
      aoStatus(`Norma atualizada para ${codigo}.`);
      await carregar();
    } catch (err) {
      aoStatus((err as Error).message);
    }
  };

  const exportar = async () => {
    try {
      const res = await chamar<{ cancelado: boolean; caminho: string }>(
        "exportar_com_dialogo",
        { tipo: "normas" }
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
          <button className="btn" onClick={exportar}>
            <Download size={15} /> Exportar…
          </button>
        </div>
      </div>

      <div className="split-2">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Normas por produto</h3>
            </div>
          </div>
          <DataTable
            colunas={colunas}
            linhas={linhas}
            mostrarBuscaInterna
            placeholderBusca="Filtrar produto…"
            chaveSelecionada={codigo}
            aoSelecionarLinha={(cod) => selecionar(cod)}
            alturaMax={540}
          />
        </div>

        <form className="cartao" onSubmit={salvar}>
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Configuração da norma</h3>
              <div className="cartao-subtitulo">
                {codigo ? `${codigo} — ${descricao}` : "Selecione um produto"}
              </div>
            </div>
          </div>

          <div className="form-field">
            <label
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                color: "var(--cinza-texto)",
                cursor: "pointer",
              }}
            >
              <input
                type="checkbox"
                checked={usarPersonalizada}
                onChange={(e) => setUsarPersonalizada(e.target.checked)}
              />
              Utilizar norma de transferência personalizada
            </label>
          </div>

          <div className="form-field">
            <label>Norma personalizada (unidades)</label>
            <input
              type="number"
              min={0}
              step={1}
              className="input"
              value={valor}
              onChange={(e) => setValor(parseFloat(e.target.value) || 0)}
            />
          </div>

          <button type="submit" className="btn btn-primario" disabled={!codigo}>
            <Save size={15} /> Salvar
          </button>
        </form>
      </div>
    </div>
  );
};
