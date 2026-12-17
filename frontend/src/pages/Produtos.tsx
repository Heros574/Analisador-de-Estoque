import React, { useCallback, useEffect, useState } from "react";
import { Download, Plus, Save, Search, Trash2 } from "lucide-react";
import { chamar, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";

const CAMPOS_NUM: { campo: string; rotulo: string }[] = [
  { campo: "estoque", rotulo: "Estoque" },
  { campo: "reservado_oc", rotulo: "Reservado OC" },
  { campo: "reservado", rotulo: "Reservado" },
  { campo: "produzir", rotulo: "Produzir" },
  { campo: "disponivel", rotulo: "Disponível (estoque virtual)" },
  { campo: "faturado", rotulo: "Faturado (venda/mês)" },
  { campo: "estoque_fabalmgal", rotulo: "Estoque FAB/AL/MG" },
  { campo: "reservfabalmgal", rotulo: "Reservado FAB/AL/MG" },
  { campo: "dias_estoque", rotulo: "Dias de estoque" },
];

interface FormProduto {
  codigo: string;
  descricao: string;
  unidade: string;
  empresa: string;
  valor_unitario: string;
  cubagem_unitaria: string;
  [k: string]: string | number;
}

function formVazio(): FormProduto {
  const f: FormProduto = {
    codigo: "",
    descricao: "",
    unidade: "",
    empresa: "",
    valor_unitario: "",
    cubagem_unitaria: "",
  };
  for (const c of CAMPOS_NUM) f[c.campo] = 0;
  return f;
}

interface Props {
  aoStatus: (msg: string) => void;
}

export const PaginaProdutos: React.FC<Props> = ({ aoStatus }) => {
  const [busca, setBusca] = useState("");
  const [ordem, setOrdem] = useState("codigo");
  const [ordens, setOrdens] = useState<string[]>(["codigo", "descricao", "estoque", "disponivel", "dias_estoque", "carteira"]);
  const [colunas, setColunas] = useState<string[]>([]);
  const [linhas, setLinhas] = useState<Celula[][]>([]);
  const [total, setTotal] = useState(0);

  const [codigoOriginal, setCodigoOriginal] = useState<string | null>(null);
  const [form, setForm] = useState<FormProduto>(formVazio);
  const [marcarManual, setMarcarManual] = useState(true);
  const [manuais, setManuais] = useState<string[]>([]);

  const carregar = async (b = busca, o = ordem) => {
    try {
      const res = await chamar<{
        colunas: string[];
        linhas: Celula[][];
        total: number;
        ordens: string[];
      }>("listar_produtos", { busca: b, ordem: o });
      setColunas(res.colunas);
      setLinhas(res.linhas);
      setTotal(res.total);
      setOrdens(res.ordens);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const selecionar = useCallback(async (cod: string) => {
    try {
      const p = await chamar<Record<string, unknown> | null>("obter_produto", { codigo: cod });
      if (!p) return;
      setCodigoOriginal(String(p.codigo));
      const novo = formVazio();
      novo.codigo = String(p.codigo || "");
      novo.descricao = String(p.descricao || "");
      novo.unidade = String(p.unidade || "");
      novo.empresa = String(p.empresa || "");
      novo.valor_unitario = p.valor_unitario == null ? "" : String(p.valor_unitario);
      novo.cubagem_unitaria = p.cubagem_unitaria == null ? "" : String(p.cubagem_unitaria);
      for (const c of CAMPOS_NUM) {
        novo[c.campo] = Number(p[c.campo] ?? 0);
      }
      setForm(novo);
      setManuais(Array.isArray(p.manuais) ? (p.manuais as string[]) : []);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  }, [aoStatus]);

  const limparNovo = () => {
    setCodigoOriginal(null);
    setForm(formVazio());
    setManuais([]);
  };

  const salvar = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await chamar<{ codigo: string; manuais: string[] }>("salvar_produto", {
        dados: form,
        codigo_original: codigoOriginal,
        marcar_manual: marcarManual,
      });
      aoStatus(
        `Produto ${res.codigo} salvo` +
          (res.manuais.length ? ` (${res.manuais.length} campo(s) manual(is))` : "")
      );
      await carregar();
      await selecionar(res.codigo);
    } catch (err) {
      aoStatus((err as Error).message);
    }
  };

  const excluir = async () => {
    const cod = form.codigo.trim();
    if (!cod) return;
    if (!window.confirm(`Excluir o produto ${cod} e dados relacionados (posições, normas, giro)?`)) {
      return;
    }
    try {
      await chamar("excluir_produto", { codigo: cod });
      aoStatus(`Produto ${cod} excluído.`);
      limparNovo();
      await carregar();
    } catch (err) {
      aoStatus((err as Error).message);
    }
  };

  const exportar = async () => {
    try {
      const res = await chamar<{ cancelado: boolean; caminho: string }>(
        "exportar_com_dialogo",
        { tipo: "produtos" }
      );
      if (!res.cancelado) aoStatus(`Exportado: ${res.caminho}`);
    } catch (err) {
      aoStatus((err as Error).message);
    }
  };

  return (
    <div className="page-stack">
      <div className="cartao" style={{ padding: "12px 16px" }}>
        <div className="toolbar">
          <div style={{ position: "relative", minWidth: 260, flex: 1, maxWidth: 420 }}>
            <Search
              size={15}
              style={{
                position: "absolute",
                left: 10,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--cinza-suave)",
              }}
            />
            <input
              className="input"
              style={{ width: "100%", paddingLeft: 32 }}
              placeholder="Buscar por código ou descrição…"
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && carregar(busca, ordem)}
            />
          </div>
          <label style={{ fontSize: 12, color: "var(--cinza-suave)", fontWeight: 600 }}>
            Ordem:
          </label>
          <select
            className="select"
            value={ordem}
            onChange={(e) => {
              setOrdem(e.target.value);
              carregar(busca, e.target.value);
            }}
          >
            {ordens.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
          <button className="btn" onClick={() => carregar(busca, ordem)}>
            Buscar
          </button>
          <button className="btn" onClick={limparNovo}>
            <Plus size={15} /> Novo
          </button>
          <button className="btn" onClick={exportar}>
            <Download size={15} /> Exportar…
          </button>
          <span style={{ marginLeft: "auto", fontSize: 12, color: "var(--cinza-suave)" }}>
            {total} produto(s) exibido(s)
          </span>
        </div>
      </div>

      <div className="split-2">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Produtos</h3>
              <div className="cartao-subtitulo">
                Clique em uma linha para carregar a ficha ao lado
              </div>
            </div>
          </div>
          <DataTable
            colunas={colunas}
            linhas={linhas}
            chaveSelecionada={codigoOriginal}
            aoSelecionarLinha={selecionar}
            alturaMax={600}
          />
        </div>

        <form className="cartao" onSubmit={salvar}>
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Ficha do produto</h3>
              <div className="cartao-subtitulo">
                {codigoOriginal ? `Editando ${codigoOriginal}` : "Novo cadastro"}
              </div>
            </div>
          </div>

          <div className="form-grid">
            <div className="form-field">
              <label>Código*</label>
              <input
                className="input"
                value={form.codigo}
                readOnly={codigoOriginal !== null}
                onChange={(e) => setForm({ ...form, codigo: e.target.value })}
                placeholder="código do produto"
                required
              />
            </div>
            <div className="form-field">
              <label>Unidade</label>
              <input
                className="input"
                value={form.unidade}
                onChange={(e) => setForm({ ...form, unidade: e.target.value })}
              />
            </div>
            <div className="form-field full">
              <label>Descrição*</label>
              <input
                className="input"
                value={form.descricao}
                onChange={(e) => setForm({ ...form, descricao: e.target.value })}
                required
              />
            </div>
            <div className="form-field full">
              <label>Empresa</label>
              <input
                className="input"
                value={form.empresa}
                onChange={(e) => setForm({ ...form, empresa: e.target.value })}
              />
            </div>

            {CAMPOS_NUM.map(({ campo, rotulo }) => (
              <div className="form-field" key={campo}>
                <label>{rotulo}</label>
                <input
                  type="number"
                  step="any"
                  className="input"
                  value={form[campo]}
                  onChange={(e) =>
                    setForm({ ...form, [campo]: parseFloat(e.target.value) || 0 })
                  }
                />
              </div>
            ))}

            <div className="form-field">
              <label>Valor unitário (R$)</label>
              <input
                className="input"
                placeholder="ex.: 12.50"
                value={form.valor_unitario}
                onChange={(e) => setForm({ ...form, valor_unitario: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Cubagem unitária (m³)</label>
              <input
                className="input"
                placeholder="ex.: 0.085"
                value={form.cubagem_unitaria}
                onChange={(e) => setForm({ ...form, cubagem_unitaria: e.target.value })}
              />
            </div>

            <div className="form-field full" style={{ marginTop: 4 }}>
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
                  checked={marcarManual}
                  onChange={(e) => setMarcarManual(e.target.checked)}
                />
                Marcar campos alterados como edição manual
              </label>
              <span style={{ fontSize: 11.5, color: "var(--cinza-suave)" }}>
                Campos manuais: {manuais.length ? manuais.join(", ") : "—"}
              </span>
            </div>
          </div>

          <div style={{ display: "flex", gap: 10, marginTop: 6 }}>
            <button type="submit" className="btn btn-primario" style={{ flex: 1 }}>
              <Save size={15} /> Salvar
            </button>
            <button
              type="button"
              className="btn btn-perigo"
              disabled={!codigoOriginal}
              onClick={excluir}
            >
              <Trash2 size={15} /> Excluir
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
