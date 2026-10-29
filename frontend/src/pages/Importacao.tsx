import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileSpreadsheet,
  FolderOpen,
  Play,
  Trash2,
  Upload,
} from "lucide-react";
import { chamar, type Celula } from "../api/ponte";
import { DataTable } from "../components/DataTable";

interface Previa {
  arquivo: string;
  origem: string;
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
  pode_importar: boolean;
}

const ESTRATEGIAS = [
  { valor: "preservar_manual", rotulo: "Preservar edições manuais (recomendado)" },
  { valor: "atualizar", rotulo: "Sobrescrever tudo com a planilha" },
  { valor: "manter", rotulo: "Manter cadastros existentes (importar só novos)" },
];

interface Props {
  aoStatus: (msg: string) => void;
}

export const PaginaImportacao: React.FC<Props> = ({ aoStatus }) => {
  const [caminho, setCaminho] = useState("");
  const [previa, setPrevia] = useState<Previa | null>(null);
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

  const analisar = async (arq = caminho) => {
    if (!arq) {
      aoStatus("Escolha um arquivo primeiro.");
      return;
    }
    setAnalisando(true);
    try {
      const p = await chamar<Previa>("analisar_importacao", { caminho: arq });
      setPrevia(p);
      aoStatus(`Arquivo analisado: ${p.total_produtos} produto(s) na planilha.`);
    } catch (e) {
      aoStatus((e as Error).message);
    } finally {
      setAnalisando(false);
    }
  };

  const escolher = async () => {
    try {
      const res = await chamar<{ caminho: string | null }>("escolher_arquivo_importacao");
      if (res.caminho) {
        setCaminho(res.caminho);
        setPrevia(null);
        await analisar(res.caminho);
      }
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const importarAgora = async () => {
    if (!previa || !previa.pode_importar) return;
    const rotulo = ESTRATEGIAS.find((e) => e.valor === estrategia)?.rotulo || estrategia;
    if (
      !window.confirm(
        `Aplicar a importação com a estratégia:\n\n“${rotulo}”?\n\nA operação é transacional: em caso de erro, nada é gravado.`
      )
    ) {
      return;
    }
    setImportando(true);
    try {
      const resumo = await chamar<Record<string, number>>("aplicar_importacao", {
        estrategia,
      });
      aoStatus(
        `Importação concluída: +${resumo.novos} novos, ${resumo.atualizados} atualizados, ${resumo.mantidos} mantidos.`
      );
      await analisar(caminho);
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

  return (
    <div className="page-stack">
      {/* Seleção de arquivo */}
      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Arquivo de origem</h3>
            <div className="cartao-subtitulo">
              Planilha padrão (.xlsx/.xlsm) ou estoque virtual Sankhya (.xls/.xlsx/.csv) — macros não são executadas
            </div>
          </div>
          <button className="btn btn-primario" onClick={escolher}>
            <FolderOpen size={15} /> Escolher arquivo…
          </button>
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
        </div>

        {!previa ? (
          <div style={{ color: "var(--cinza-suave)", fontSize: 13 }}>
            Escolha um arquivo para analisar.
          </div>
        ) : previa.problemas.length > 0 ? (
          <div className="alerta-box perigo">
            <strong>Não foi possível validar a planilha:</strong>
            <ul style={{ margin: "6px 0 0", paddingLeft: 20 }}>
              {previa.problemas.map((p, i) => (
                <li key={i}>{p}</li>
              ))}
            </ul>
          </div>
        ) : (
          <>
            <div className="resumo-chips">
              <div className="resumo-chip">
                <div className="resumo-chip-rotulo">Origem</div>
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
            onClick={() => analisar(caminho)}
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
    </div>
  );
};
