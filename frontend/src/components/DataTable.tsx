import React, { useDeferredValue, useEffect, useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Search,
} from "lucide-react";
import type { Celula } from "../api/ponte";

const COLLATOR_PT_BR = new Intl.Collator("pt-BR", { numeric: true });
const cacheIndiceTexto = new WeakMap<Celula[][], string[]>();

function normalizar(texto: string): string {
  return (texto || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function obterIndiceTexto(linhas: Celula[][]): string[] {
  let indice = cacheIndiceTexto.get(linhas);
  if (!indice) {
    indice = linhas.map((l) => normalizar(l.map((c) => c.t).join(" ")));
    cacheIndiceTexto.set(linhas, indice);
  }
  return indice;
}

interface Props {
  colunas: string[];
  linhas: Celula[][];
  filtroExterno?: string;
  mostrarBuscaInterna?: boolean;
  placeholderBusca?: string;
  chaveSelecionada?: string | null;
  chavesDestacadas?: Set<string> | null;
  modoSelecaoMultipla?: boolean;
  selecionadosMultiplos?: Set<string>;
  aoAlternarSelecao?: (chave: string) => void;
  aoMarcarVisiveis?: (chaves: string[], marcar: boolean) => void;
  rotuloColunaSelecao?: string;
  rotuloConfirmarLinha?: string;
  aoConfirmarLinha?: (chave: string, linha: Celula[]) => void;
  rotuloAcaoLinha?: string;
  aoAcaoLinha?: (chave: string, linha: Celula[]) => void;
  desabilitarAcoesLinha?: boolean;
  aoSelecionarLinha?: (primeiraColuna: string, linha: Celula[]) => void;
  alturaMax?: number;
  semScroll?: boolean;
  vazioTexto?: string;
  tamanhoPagina?: number;
  cellTitulos?: string[]; // título para o tooltip da primeira coluna (linha a linha)
}

const DataTableBase: React.FC<Props> = ({
  colunas,
  linhas,
  filtroExterno,
  mostrarBuscaInterna = false,
  placeholderBusca = "Filtrar registros…",
  chaveSelecionada,
  chavesDestacadas,
  modoSelecaoMultipla = false,
  selecionadosMultiplos,
  aoAlternarSelecao,
  aoMarcarVisiveis,
  rotuloColunaSelecao = "Sugerir compra",
  rotuloConfirmarLinha,
  aoConfirmarLinha,
  rotuloAcaoLinha,
  aoAcaoLinha,
  desabilitarAcoesLinha = false,
  aoSelecionarLinha,
  alturaMax = 540,
  semScroll = false,
  vazioTexto = "Nenhum registro encontrado.",
  tamanhoPagina = 50,
  cellTitulos,
}) => {
  const [buscaLocal, setBuscaLocal] = useState("");
  const [ordemCol, setOrdemCol] = useState<number | null>(null);
  const [asc, setAsc] = useState(true);
  const [pagina, setPagina] = useState(0);

  const termoBruto = normalizar(filtroExterno !== undefined ? filtroExterno : buscaLocal);
  const termo = useDeferredValue(termoBruto);

  useEffect(() => {
    setPagina(0);
  }, [termo, linhas]);

  const filtradas = useMemo(() => {
    let base: Celula[][];
    if (!termo) {
      base = linhas;
    } else {
      const indiceTexto = obterIndiceTexto(linhas);
      base = linhas.filter((_, idx) => indiceTexto[idx].includes(termo));
    }

    if (ordemCol === null) return base;
    const copia = [...base];
    copia.sort((a, b) => {
      const ca = a[ordemCol];
      const cb = b[ordemCol];
      if (!ca && !cb) return 0;
      if (!ca) return 1;
      if (!cb) return -1;
      if (typeof ca.v === "number" && typeof cb.v === "number") {
        return asc ? ca.v - cb.v : cb.v - ca.v;
      }
      return asc
        ? COLLATOR_PT_BR.compare(ca.t, cb.t)
        : COLLATOR_PT_BR.compare(cb.t, ca.t);
    });
    return copia;
  }, [linhas, termo, ordemCol, asc]);

  const totalPaginas = Math.max(1, Math.ceil(filtradas.length / tamanhoPagina));
  const paginaSegura = Math.min(pagina, totalPaginas - 1);
  const visiveis = useMemo(
    () =>
      filtradas.slice(
        paginaSegura * tamanhoPagina,
        (paginaSegura + 1) * tamanhoPagina
      ),
    [filtradas, paginaSegura, tamanhoPagina]
  );

  const alternarOrdem = (idx: number) => {
    if (ordemCol === idx) {
      setAsc(!asc);
    } else {
      setOrdemCol(idx);
      setAsc(true);
    }
    setPagina(0);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {(mostrarBuscaInterna || totalPaginas > 1 || modoSelecaoMultipla) && (
        <div className="toolbar">
          {mostrarBuscaInterna && (
            <div style={{ position: "relative", flex: 1, maxWidth: 380 }}>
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
                placeholder={placeholderBusca}
                value={buscaLocal}
                onChange={(e) => setBuscaLocal(e.target.value)}
              />
            </div>
          )}

          {modoSelecaoMultipla && aoMarcarVisiveis && (
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <button
                type="button"
                className="btn"
                style={{ padding: "5px 10px", fontSize: 12 }}
                onClick={() =>
                  aoMarcarVisiveis(
                    filtradas.map((l) => l[0]?.t ?? "").filter(Boolean),
                    true
                  )
                }
              >
                Marcar todos ({filtradas.length})
              </button>
              <button
                type="button"
                className="btn"
                style={{ padding: "5px 10px", fontSize: 12 }}
                onClick={() =>
                  aoMarcarVisiveis(
                    filtradas.map((l) => l[0]?.t ?? "").filter(Boolean),
                    false
                  )
                }
              >
                Desmarcar todos
              </button>
            </div>
          )}

          <div
            style={{
              marginLeft: "auto",
              display: "flex",
              alignItems: "center",
              gap: 8,
              fontSize: 12,
              color: "var(--cinza-suave)",
            }}
          >
            <span>
              {filtradas.length} de {linhas.length} registro(s)
            </span>
            {totalPaginas > 1 && (
              <>
                <button
                  type="button"
                  className="btn"
                  style={{ padding: "4px 8px" }}
                  disabled={paginaSegura <= 0}
                  onClick={() => setPagina((p) => Math.max(0, p - 1))}
                  title="Página anterior"
                >
                  <ChevronLeft size={14} />
                </button>
                <span style={{ fontWeight: 600, color: "var(--cinza-texto)" }}>
                  Pág. {paginaSegura + 1}/{totalPaginas}
                </span>
                <button
                  type="button"
                  className="btn"
                  style={{ padding: "4px 8px" }}
                  disabled={paginaSegura >= totalPaginas - 1}
                  onClick={() => setPagina((p) => Math.min(totalPaginas - 1, p + 1))}
                  title="Próxima página"
                >
                  <ChevronRight size={14} />
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {filtradas.length === 0 ? (
        <div
          style={{
            padding: "28px 16px",
            textAlign: "center",
            color: "var(--cinza-suave)",
            border: "1px dashed var(--cinza-borda-forte)",
            borderRadius: 8,
            background: "var(--cinza-fundo)",
          }}
        >
          {vazioTexto}
        </div>
      ) : (
        <div
          className={`tabela-wrap${semScroll ? " sem-scroll" : ""}`}
          style={semScroll ? { maxHeight: "none", overflow: "visible" } : { maxHeight: alturaMax }}
        >
          <table className="tabela">
            <thead>
              <tr>
                {modoSelecaoMultipla && (
                  <th style={{ width: 52, textAlign: "center" }}>{rotuloColunaSelecao}</th>
                )}
                {colunas.map((col, idx) => (
                  <th key={idx} onClick={() => alternarOrdem(idx)}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                      {col}
                      {ordemCol === idx ? (
                        asc ? (
                          <ArrowUp size={13} color="var(--marca-escura)" />
                        ) : (
                          <ArrowDown size={13} color="var(--marca-escura)" />
                        )
                      ) : (
                        <ArrowUpDown size={12} style={{ opacity: 0.35 }} />
                      )}
                    </span>
                  </th>
                ))}
                {aoConfirmarLinha && (
                  <th style={{ width: 155, textAlign: "center" }}>
                    {rotuloConfirmarLinha || "Confirmar Compra"}
                  </th>
                )}
                {aoAcaoLinha && (
                  <th style={{ width: 130, textAlign: "center" }}>Ações</th>
                )}
              </tr>
            </thead>
            <tbody>
              {visiveis.map((linha, rIdx) => {
                const originalIdx = paginaSegura * tamanhoPagina + rIdx;
                const chave = linha[0]?.t ?? String(originalIdx);
                const marcadaCheck = Boolean(
                  modoSelecaoMultipla && selecionadosMultiplos?.has(chave)
                );
                const destacada = Boolean(
                  marcadaCheck ||
                    (chavesDestacadas && chavesDestacadas.has(chave)) ||
                    (chaveSelecionada != null && chaveSelecionada === chave)
                );
                const clicavel = Boolean(aoSelecionarLinha || (modoSelecaoMultipla && aoAlternarSelecao));
                return (
                  <tr
                    key={`${chave}-${rIdx}`}
                    className={destacada ? "selecionada" : undefined}
                    style={{ cursor: clicavel ? "pointer" : "default" }}
                    onClick={() => {
                      if (modoSelecaoMultipla && aoAlternarSelecao) {
                        aoAlternarSelecao(chave);
                      } else if (aoSelecionarLinha) {
                        aoSelecionarLinha(chave, linha);
                      }
                    }}
                  >
                    {modoSelecaoMultipla && (
                      <td
                        style={{ textAlign: "center" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          checked={marcadaCheck}
                          onChange={() => aoAlternarSelecao && aoAlternarSelecao(chave)}
                          data-testid={`chk-sugerir-${chave}`}
                        />
                      </td>
                    )}
                    {linha.map((cel, cIdx) => {
                      const classes: string[] = [];
                      if (typeof cel.v === "number") classes.push("num");
                      else if (cIdx === 0) classes.push("col-chave");
                      if (cel.tom) classes.push(`tom-${cel.tom}`);
                      const title = cellTitulos && cIdx === 0 ? cellTitulos[originalIdx] : undefined;
                      return (
                        <td key={cIdx} className={classes.join(" ") || undefined} title={String(title || "")}>
                          {cel.t}
                        </td>
                      );
                    })}
                    {aoConfirmarLinha && (
                      <td
                        style={{ textAlign: "center", whiteSpace: "nowrap" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          className="btn"
                          disabled={desabilitarAcoesLinha}
                          style={{
                            padding: "4px 10px",
                            fontSize: 11.5,
                            fontWeight: 700,
                            background: "var(--verde-claro)",
                            borderColor: "var(--verde)",
                            color: "var(--verde)",
                          }}
                          onClick={() => aoConfirmarLinha(chave, linha)}
                          data-testid={`btn-confirmar-compra-${chave}`}
                        >
                          {rotuloConfirmarLinha || "Confirmar Compra"}
                        </button>
                      </td>
                    )}
                    {aoAcaoLinha && (
                      <td
                        style={{ textAlign: "center" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          className="btn btn-perigo"
                          disabled={desabilitarAcoesLinha}
                          style={{ padding: "3px 9px", fontSize: 11.5 }}
                          onClick={() => aoAcaoLinha(chave, linha)}
                          data-testid={`btn-remover-sugerido-${chave}`}
                        >
                          {rotuloAcaoLinha || "Remover sugerido"}
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export const DataTable = React.memo(DataTableBase);
