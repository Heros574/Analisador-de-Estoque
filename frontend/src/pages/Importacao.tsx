import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  FolderOpen,
  PackagePlus,
  Play,
  Receipt,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { chamar, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";
import { notificarErroSistema } from "../utils/erros";

interface Previa {
  arquivo: string;
  origem: string;
  tipo_importacao?: string;
  tabelas_destino?: string[];
  amostra?: { colunas: string[]; linhas: Celula[][] };
  emissao: string | null;
  abas: string[];
  problemas: string[];
  avisos: string[];
  duplicados: string[];
  invalidos: string[];
  n_novos: number;
  n_existentes: number;
  n_duplicados: number;
  n_invalidos: number;
  total_produtos: number;
  total_posicoes: number;
  total_normas: number;
  total_giros: number;
  total_carteira: number;
  total_faturamento?: number;
  pode_importar: boolean;
}

const ESTRATEGIAS = [
  { valor: "preservar_manual", rotulo: "Preservar edições manuais (recomendado)" },
  { valor: "atualizar", rotulo: "Sobrescrever tudo com a planilha" },
  { valor: "manter", rotulo: "Manter cadastros existentes (importar só novos)" },
];

type TipoImportacaoId = "cadastro" | "faturamento" | "estoque";

interface OpcaoTipoImportacao {
  valor: TipoImportacaoId;
  rotulo: string;
  descricao: string;
  tabelas: string[];
  icone: React.ReactNode;
}

const TIPOS_IMPORTACAO: OpcaoTipoImportacao[] = [
  {
    valor: "cadastro",
    rotulo: "Cadastro de novos produtos",
    descricao: "SKUs, status, cubagem, paletização e grupo de produto",
    tabelas: ["produtos"],
    icone: <PackagePlus size={16} />,
  },
  {
    valor: "faturamento",
    rotulo: "Produtos faturados",
    descricao: "Notas faturadas, demanda operacional 2026 e Curva ABC",
    tabelas: ["faturamento_registros", "demanda_2026", "produtos"],
    icone: <Receipt size={16} />,
  },
  {
    valor: "estoque",
    rotulo: "Estoque",
    descricao: "Estado atual do galpão (saldos Sankhya ou posições/normas)",
    tabelas: ["produtos", "estoque_atual", "posicoes", "normas"],
    icone: <Boxes size={16} />,
  },
];

interface ResumoSucessoImportacao {
  arquivo: string;
  origem: string;
  novos: number;
  atualizados: number;
  mantidos: number;
  faturamento: number;
  posicoes: number;
  normas: number;
}

interface Props {
  aoStatus: (msg: string) => void;
}

export const PaginaImportacao: React.FC<Props> = ({ aoStatus }) => {
  const [caminho, setCaminho] = useState("");
  const [tipoImportacao, setTipoImportacao] = useState<TipoImportacaoId>("estoque");
  const [previa, setPrevia] = useState<Previa | null>(null);
  const [modalSucesso, setModalSucesso] = useState<ResumoSucessoImportacao | null>(null);
  const [estrategia, setEstrategia] = useState("preservar_manual");
  const [analisando, setAnalisando] = useState(false);
  const [importando, setImportando] = useState(false);
  const [histCols, setHistCols] = useState<string[]>([]);
  const [histLinhas, setHistLinhas] = useState<Celula[][]>([]);

  const carregarHistorico = async () => {
    try {
      const h = await chamar<{ colunas: string[]; linhas: Celula[][] }>("historico_importacoes");
      setHistCols(h.colunas);
      setHistLinhas(h.linhas);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregarHistorico();
  }, []);

  const analisar = async (arq = caminho, tipo = tipoImportacao) => {
    if (!arq) {
      notificarErroSistema("Escolha um arquivo primeiro.", "importacao");
      return;
    }
    setAnalisando(true);
    try {
      const p = await chamar<Previa>("analisar_importacao", {
        caminho: arq,
        tipo_importacao: tipo,
      });
      if (p.problemas.length > 0) {
        setPrevia(null);
        notificarErroSistema(p.problemas.join(" | "), "importacao");
      } else {
        setPrevia(p);
        if (p.origem === "Faturamento2026") {
          aoStatus(
            `Arquivo analisado: ${p.total_faturamento || 0} registro(s) de faturamento (${p.total_produtos} SKUs).`
          );
        } else {
          aoStatus(`Arquivo analisado: ${p.total_produtos} produto(s) na planilha.`);
        }
      }
    } catch (e) {
      setPrevia(null);
      aoStatus((e as Error).message);
    } finally {
      setAnalisando(false);
    }
  };

  const selecionarTipo = async (novoTipo: TipoImportacaoId) => {
    setTipoImportacao(novoTipo);
    if (caminho) {
      await analisar(caminho, novoTipo);
    }
  };

  const escolher = async () => {
    try {
      const res = await chamar<{ caminho: string | null }>("escolher_arquivo_importacao");
      if (res.caminho) {
        setCaminho(res.caminho);
        setPrevia(null);
        await analisar(res.caminho, tipoImportacao);
      }
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const importarAgora = async () => {
    if (!previa || !previa.pode_importar) return;
    const rotulo = ESTRATEGIAS.find((e) => e.valor === estrategia)?.rotulo || estrategia;
    const destinoTxt =
      previa.tabelas_destino && previa.tabelas_destino.length > 0
        ? `\nTabelas de destino: ${previa.tabelas_destino.join(", ")}\n`
        : "";
    if (
      !window.confirm(
        `Aplicar a importação (${previa.origem}) com a estratégia:\n\n“${rotulo}”?${destinoTxt}\nA operação é transacional: em caso de erro, nada é gravado.`
      )
    ) {
      return;
    }
    setImportando(true);
    const arquivoImportado = previa.arquivo;
    const origemImportada = previa.origem;
    try {
      const resumo = await chamar<Record<string, number>>("aplicar_importacao", {
        estrategia,
      });
      const detFat = resumo.faturamento ? `, ${resumo.faturamento} reg. faturamento` : "";
      aoStatus(
        `Importação concluída: +${resumo.novos} novos, ${resumo.atualizados} atualizados, ${resumo.mantidos} mantidos${detFat}.`
      );
      setCaminho("");
      setPrevia(null);
      setModalSucesso({
        arquivo: arquivoImportado,
        origem: origemImportada,
        novos: Number(resumo.novos || 0),
        atualizados: Number(resumo.atualizados || 0),
        mantidos: Number(resumo.mantidos || 0),
        faturamento: Number(resumo.faturamento || resumo.faturamento_inseridos || 0),
        posicoes: Number(resumo.posicoes || 0),
        normas: Number(resumo.normas || 0),
      });
      await carregarHistorico();
    } catch (e) {
      aoStatus((e as Error).message);
    } finally {
      setImportando(false);
    }
  };

  const apagarTudo = async () => {
    if (
      !window.confirm(
        "Isso vai APAGAR todos os produtos, posições, normas, giro, carteira e o histórico de importações.\n\nUm backup automático do banco será criado antes da exclusão.\n\nDeseja continuar?"
      )
    ) {
      return;
    }
    if (!window.confirm("Última confirmação: apagar TODOS os dados importados agora?")) {
      return;
    }
    try {
      const res = await chamar<{ removidos: number; backup: string }>("apagar_importacoes");
      setPrevia(null);
      aoStatus(`Limpeza concluída (${res.removidos} registros). Backup: ${res.backup}`);
      await carregarHistorico();
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const amostraColunas = previa?.amostra?.colunas || [];
  const amostraLinhas = previa?.amostra?.linhas || [];

  return (
    <div className="page-stack">
      {/* Seleção de tipo e arquivo */}
      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Tipo e arquivo de importação</h3>
            <div className="cartao-subtitulo">
              Selecione o tipo de dado para direcionar às tabelas corretas do banco — macros não são executadas
            </div>
          </div>
          <button className="btn btn-primario" onClick={escolher}>
            <FolderOpen size={15} /> Escolher arquivo…
          </button>
        </div>

        {/* Seletores de Tipo de Importação */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: 10,
          }}
        >
          {TIPOS_IMPORTACAO.map((op) => {
            const ativo = tipoImportacao === op.valor;
            return (
              <button
                key={op.valor}
                type="button"
                onClick={() => selecionarTipo(op.valor)}
                style={{
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "flex-start",
                  gap: 6,
                  padding: "12px 14px",
                  borderRadius: 8,
                  border: ativo
                    ? "2px solid var(--marca)"
                    : "1px solid var(--cinza-borda-forte)",
                  background: ativo ? "var(--marca-clara)" : "var(--branco)",
                  cursor: "pointer",
                  textAlign: "left",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    fontWeight: 700,
                    fontSize: 13.5,
                    color: ativo ? "var(--marca-escura)" : "var(--grafite)",
                  }}
                >
                  {op.icone}
                  <span>{op.rotulo}</span>
                </div>
                <div style={{ fontSize: 11.5, color: "var(--cinza-suave)", lineHeight: 1.35 }}>
                  {op.descricao}
                </div>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 4,
                    flexWrap: "wrap",
                    marginTop: "auto",
                    paddingTop: 2,
                  }}
                >
                  <Database size={11} color="var(--cinza-suave)" />
                  {op.tabelas.map((tb) => (
                    <span
                      key={tb}
                      style={{
                        fontSize: 10.5,
                        fontFamily: "monospace",
                        background: ativo ? "var(--branco)" : "var(--cinza-fundo)",
                        border: "1px solid var(--cinza-borda)",
                        borderRadius: 4,
                        padding: "1px 6px",
                        color: "var(--cinza-texto)",
                      }}
                    >
                      {tb}
                    </span>
                  ))}
                </div>
              </button>
            );
          })}
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            background: "var(--cinza-fundo)",
            border: "1px dashed var(--cinza-borda-forte)",
            borderRadius: 8,
            padding: "12px 16px",
          }}
        >
          <FileSpreadsheet size={22} color="var(--marca-escura)" />
          <span style={{ fontSize: 13, color: caminho ? "var(--cinza-texto)" : "var(--cinza-suave)" }}>
            {caminho || "Nenhum arquivo selecionado."}
          </span>
        </div>
      </div>

      {/* Prévia */}
      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Prévia da importação</h3>
            <div className="cartao-subtitulo">Nenhum dado é gravado nesta etapa</div>
          </div>
          {previa && previa.tabelas_destino && previa.tabelas_destino.length > 0 && (
            <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
              <span style={{ fontSize: 12, color: "var(--cinza-suave)", fontWeight: 600 }}>
                Tabelas de destino:
              </span>
              {previa.tabelas_destino.map((tb) => (
                <span
                  key={tb}
                  style={{
                    fontSize: 11.5,
                    fontFamily: "monospace",
                    fontWeight: 600,
                    background: "var(--marca-clara)",
                    border: "1px solid var(--marca-clara-2)",
                    color: "var(--marca-escura)",
                    borderRadius: 6,
                    padding: "2px 8px",
                  }}
                >
                  {tb}
                </span>
              ))}
            </div>
          )}
        </div>

        {!previa ? (
          <div style={{ color: "var(--cinza-suave)", fontSize: 13 }}>
            Escolha um arquivo para analisar.
          </div>
        ) : (
          <>
            <div className="resumo-chips">
              <div className="resumo-chip">
                <div className="resumo-chip-rotulo">Origem identificada</div>
                <div className="resumo-chip-valor">
                  {previa.origem}
                  {previa.emissao ? ` • ${previa.emissao}` : ""}
                </div>
              </div>
              <div className="resumo-chip">
                <div className="resumo-chip-rotulo">Produtos na planilha</div>
                <div className="resumo-chip-valor">
                  {previa.total_produtos} (+{previa.n_novos} novos / {previa.n_existentes} exist.)
                </div>
              </div>
              {previa.origem === "Faturamento2026" ? (
                <div className="resumo-chip">
                  <div className="resumo-chip-rotulo">Registros de faturamento</div>
                  <div className="resumo-chip-valor">{previa.total_faturamento || 0} linhas</div>
                </div>
              ) : (
                <>
                  <div className="resumo-chip">
                    <div className="resumo-chip-rotulo">Posições / Normas</div>
                    <div className="resumo-chip-valor">
                      {previa.total_posicoes} • {previa.total_normas}
                    </div>
                  </div>
                  <div className="resumo-chip">
                    <div className="resumo-chip-rotulo">Giro / Carteira</div>
                    <div className="resumo-chip-valor">
                      {previa.total_giros} • {previa.total_carteira}
                    </div>
                  </div>
                </>
              )}
            </div>

            {previa.avisos.length === 0 &&
            previa.duplicados.length === 0 &&
            previa.invalidos.length === 0 ? (
              <div className="alerta-box ok" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <CheckCircle2 size={16} /> Nenhum problema encontrado na leitura.
              </div>
            ) : (
              <div className="alerta-box aviso" style={{ maxHeight: 150, overflowY: "auto" }}>
                {previa.avisos.map((a, i) => (
                  <div key={`a-${i}`}>⚠ {a}</div>
                ))}
                {previa.duplicados.map((c, i) => (
                  <div key={`d-${i}`}>⚠ Código duplicado ignorado: {c}</div>
                ))}
                {previa.invalidos.map((c, i) => (
                  <div key={`inv-${i}`}>⚠ Linha inválida (sem descrição): {c}</div>
                ))}
              </div>
            )}

            {/* Tabela de amostra dos dados identificados */}
            {amostraColunas.length > 0 && amostraLinhas.length > 0 && (
              <div style={{ marginTop: 4 }}>
                <div
                  style={{
                    fontSize: 12.5,
                    fontWeight: 700,
                    color: "var(--grafite)",
                    marginBottom: 6,
                  }}
                >
                  Dados identificados na planilha (amostra das primeiras {amostraLinhas.length} linhas):
                </div>
                <DataTable
                  colunas={amostraColunas}
                  linhas={amostraLinhas}
                  alturaMax={260}
                  mostrarBuscaInterna={true}
                  placeholderBusca="Filtrar na amostra identificada…"
                />
              </div>
            )}
          </>
        )}

        <div className="toolbar" style={{ marginTop: 4 }}>
          <label style={{ fontSize: 12.5, fontWeight: 600, color: "var(--cinza-suave)" }}>
            Estratégia de conflito:
          </label>
          <select
            className="select"
            style={{ flex: 1, maxWidth: 420 }}
            value={estrategia}
            onChange={(e) => setEstrategia(e.target.value)}
          >
            {ESTRATEGIAS.map((e) => (
              <option key={e.valor} value={e.valor}>
                {e.rotulo}
              </option>
            ))}
          </select>
          <button
            className="btn"
            disabled={!caminho || analisando}
            onClick={() => analisar(caminho, tipoImportacao)}
          >
            <Play size={15} /> {analisando ? "Analisando…" : "Analisar"}
          </button>
          <button
            className="btn btn-primario"
            disabled={!previa?.pode_importar || importando}
            onClick={importarAgora}
          >
            <Upload size={15} /> {importando ? "Importando…" : "Importar agora"}
          </button>
        </div>
      </div>

      {/* Histórico */}
      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Histórico de importações</h3>
          </div>
        </div>
        <DataTable
          colunas={histCols}
          linhas={histLinhas}
          alturaMax={320}
          vazioTexto="Nenhuma importação registrada."
        />
      </div>

      {/* Zona de perigo */}
      <div className="cartao" style={{ borderColor: "var(--vermelho)" }}>
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo" style={{ color: "var(--vermelho)" }}>
              <AlertTriangle size={16} style={{ verticalAlign: "-2px", marginRight: 6 }} />
              Zona de perigo
            </h3>
            <div className="cartao-subtitulo">
              Apaga todos os produtos, posições, normas, giro, carteira e histórico de importações (cria backup antes)
            </div>
          </div>
          <button className="btn btn-perigo" onClick={apagarTudo}>
            <Trash2 size={15} /> Apagar todas as importações…
          </button>
        </div>
      </div>
      {/* Pop-up de confirmação de importação concluída */}
      {modalSucesso && (
        <div className="modal-backdrop" onClick={() => setModalSucesso(null)}>
          <div
            className="modal-card modal-alerta"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            data-testid="popup-importacao-sucesso"
          >
            <div className="modal-header" style={{ background: "var(--verde-claro)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <CheckCircle2 size={20} color="var(--verde)" />
                <div>
                  <h3 className="cartao-titulo" style={{ color: "var(--verde)" }}>
                    Importação concluída com sucesso
                  </h3>
                  <div className="cartao-subtitulo">
                    {modalSucesso.arquivo} ({modalSucesso.origem})
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="btn"
                onClick={() => setModalSucesso(null)}
                aria-label="Fechar"
              >
                <X size={16} />
              </button>
            </div>
            <div className="modal-body" style={{ padding: "18px 22px" }}>
              <div className="resumo-chips">
                <div className="resumo-chip">
                  <div className="resumo-chip-rotulo">Novos</div>
                  <div className="resumo-chip-valor">+{modalSucesso.novos}</div>
                </div>
                <div className="resumo-chip">
                  <div className="resumo-chip-rotulo">Atualizados</div>
                  <div className="resumo-chip-valor">{modalSucesso.atualizados}</div>
                </div>
                <div className="resumo-chip">
                  <div className="resumo-chip-rotulo">Mantidos</div>
                  <div className="resumo-chip-valor">{modalSucesso.mantidos}</div>
                </div>
                {modalSucesso.faturamento > 0 && (
                  <div className="resumo-chip">
                    <div className="resumo-chip-rotulo">Faturamento</div>
                    <div className="resumo-chip-valor">{modalSucesso.faturamento} reg.</div>
                  </div>
                )}
                {modalSucesso.posicoes > 0 && (
                  <div className="resumo-chip">
                    <div className="resumo-chip-rotulo">Posições</div>
                    <div className="resumo-chip-valor">{modalSucesso.posicoes}</div>
                  </div>
                )}
                {modalSucesso.normas > 0 && (
                  <div className="resumo-chip">
                    <div className="resumo-chip-rotulo">Normas</div>
                    <div className="resumo-chip-valor">{modalSucesso.normas}</div>
                  </div>
                )}
              </div>
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-primario"
                onClick={() => setModalSucesso(null)}
              >
                OK
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
