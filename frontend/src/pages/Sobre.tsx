import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  DownloadCloud,
  RefreshCw,
  Rocket,
  Save,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { chamar, type StatusAtualizacao } from "../api/ponte";

interface Props {
  statusAtual: StatusAtualizacao | null;
  aoAtualizarStatus: (st: StatusAtualizacao) => void;
  aoStatus: (m: string) => void;
}

export const PaginaSobre: React.FC<Props> = ({
  statusAtual,
  aoAtualizarStatus,
  aoStatus,
}) => {
  const [origem, setOrigem] = useState("");
  const [autoInicio, setAutoInicio] = useState(true);

  const sincronizar = async () => {
    try {
      const st = await chamar<StatusAtualizacao>("status_atualizacao");
      aoAtualizarStatus(st);
      setOrigem(st.origem);
      setAutoInicio(st.verificar_ao_iniciar);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    sincronizar();
  }, []);

  useEffect(() => {
    if (statusAtual?.estado !== "baixando") return;
    const t = setInterval(async () => {
      try {
        const st = await chamar<StatusAtualizacao>("status_atualizacao");
        aoAtualizarStatus(st);
      } catch {
        /* ignora durante polling */
      }
    }, 500);
    return () => clearInterval(t);
  }, [statusAtual?.estado]);

  const verificar = async () => {
    try {
      const st = await chamar<StatusAtualizacao>("verificar_atualizacao", { origem });
      aoAtualizarStatus(st);
      aoStatus(st.mensagem || "Verificação concluída.");
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const baixar = async () => {
    try {
      const st = await chamar<StatusAtualizacao>("baixar_atualizacao");
      aoAtualizarStatus(st);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const cancelar = async () => {
    try {
      const st = await chamar<StatusAtualizacao>("cancelar_atualizacao");
      aoAtualizarStatus(st);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const instalar = async () => {
    if (
      !window.confirm(
        "O aplicativo fará um backup automático do banco de dados, instalará a nova versão e será reiniciado.\n\nSeus dados locais serão preservados. Deseja continuar?"
      )
    ) {
      return;
    }
    try {
      await chamar("instalar_atualizacao");
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const salvarConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const st = await chamar<StatusAtualizacao>("configurar_atualizacao", {
        origem,
        verificar_ao_iniciar: autoInicio,
      });
      aoAtualizarStatus(st);
      aoStatus("Configurações de atualização salvas.");
    } catch (err) {
      aoStatus((err as Error).message);
    }
  };

  const st = statusAtual;
  const pct =
    st && typeof st.progresso === "number" ? Math.round(st.progresso * 100) : null;

  return (
    <div className="page-stack">
      {st?.falha_anterior && (
        <div className="alerta-box aviso">
          <AlertTriangle size={15} style={{ verticalAlign: "-2px", marginRight: 6 }} />
          A tentativa anterior de atualizar para a versão{" "}
          <strong>{st.falha_anterior}</strong> não completou e o sistema reverteu
          automaticamente para a versão estável.
        </div>
      )}

      <div className="cartao">
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">Atualização do Sistema</h3>
            <div className="cartao-subtitulo">
              Download verificado por SHA-256, backup prévio do banco e rollback automático
            </div>
          </div>
          <button
            className="btn btn-primario"
            onClick={verificar}
            disabled={st?.estado === "verificando" || st?.estado === "baixando"}
          >
            <RefreshCw size={15} />{" "}
            {st?.estado === "verificando" ? "Verificando…" : "Verificar atualizações"}
          </button>
        </div>

        <div className="resumo-chips">
          <div className="resumo-chip">
            <div className="resumo-chip-rotulo">Versão instalada</div>
            <div className="resumo-chip-valor">v{st?.versao_local || "1.0.0"}</div>
          </div>
          <div className="resumo-chip">
            <div className="resumo-chip-rotulo">Última versão no canal</div>
            <div className="resumo-chip-valor">
              {st?.versao_remota ? `v${st.versao_remota}` : "—"}
            </div>
          </div>
          <div className="resumo-chip">
            <div className="resumo-chip-rotulo">Estado</div>
            <div className="resumo-chip-valor">{st?.estado || "ocioso"}</div>
          </div>
          <div className="resumo-chip">
            <div className="resumo-chip-rotulo">Modo de execução</div>
            <div className="resumo-chip-valor">
              {st?.instalavel ? "Executável (.exe)" : "Desenvolvimento (código-fonte)"}
            </div>
          </div>
        </div>

        {st?.estado === "atualizado" && (
          <div className="alerta-box ok" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <CheckCircle2 size={16} /> {st.mensagem}
          </div>
        )}

        {st?.estado === "erro" && (
          <div className="alerta-box perigo">
            <strong>Não foi possível concluir:</strong> {st.mensagem}
          </div>
        )}

        {(st?.estado === "disponivel" ||
          st?.estado === "baixando" ||
          st?.estado === "pronto") && (
          <div
            className="alerta-box"
            style={{
              background: "var(--marca-clara)",
              borderColor: "var(--marca)",
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <strong style={{ fontSize: 14, color: "var(--grafite)" }}>
                  Nova versão v{st.versao_remota} disponível
                </strong>
                {st.publicado_em && (
                  <span style={{ marginLeft: 8, fontSize: 12, color: "var(--cinza-suave)" }}>
                    ({st.publicado_em})
                  </span>
                )}
              </div>
              {st.obrigatoria && (
                <span
                  style={{
                    background: "var(--vermelho)",
                    color: "var(--branco)",
                    padding: "2px 8px",
                    borderRadius: 999,
                    fontSize: 11,
                    fontWeight: 700,
                  }}
                >
                  Atualização obrigatória
                </span>
              )}
            </div>

            {st.notas && (
              <div style={{ whiteSpace: "pre-wrap", fontSize: 12.8 }}>{st.notas}</div>
            )}

            {st.estado === "baixando" && (
              <div>
                <div className="kpi-progress" style={{ height: 8 }}>
                  <div
                    className="kpi-progress-bar"
                    style={{ width: `${pct !== null ? pct : 30}%` }}
                  />
                </div>
                <div style={{ fontSize: 11.5, color: "var(--cinza-suave)", marginTop: 4 }}>
                  Baixando pacote… {pct !== null ? `${pct}%` : `${Math.round(st.baixado / 1024)} KB`}
                </div>
              </div>
            )}

            <div style={{ display: "flex", gap: 10 }}>
              {st.estado === "disponivel" && (
                <button className="btn btn-primario" onClick={baixar}>
                  <DownloadCloud size={15} /> Baixar atualização
                </button>
              )}
              {st.estado === "baixando" && (
                <button className="btn btn-perigo" onClick={cancelar}>
                  <XCircle size={15} /> Cancelar download
                </button>
              )}
              {st.estado === "pronto" && (
                <button className="btn btn-primario" onClick={instalar}>
                  <Rocket size={15} /> Instalar e reiniciar agora
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Configuração do canal */}
      <form className="cartao" onSubmit={salvarConfig}>
        <div className="cartao-header">
          <div>
            <h3 className="cartao-titulo">
              <ShieldCheck size={16} style={{ verticalAlign: "-2px", marginRight: 6 }} />
              Canal de atualização
            </h3>
            <div className="cartao-subtitulo">
              Aceita URL HTTP(S) (ex.: GitHub Releases) ou caminho de pasta compartilhada na rede (ex.: \\servidor\estoque\manifest.json)
            </div>
          </div>
        </div>

        <div className="form-field">
          <label>Endereço do manifesto (manifest.json)</label>
          <input
            className="input"
            value={origem}
            onChange={(e) => setOrigem(e.target.value)}
            placeholder={st?.origem_padrao || "https://.../manifest.json"}
          />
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
              checked={autoInicio}
              onChange={(e) => setAutoInicio(e.target.checked)}
            />
            Verificar automaticamente se há nova versão ao abrir o aplicativo
          </label>
        </div>

        <div style={{ display: "flex", gap: 10 }}>
          <button type="submit" className="btn btn-primario">
            <Save size={15} /> Salvar configurações
          </button>
          {st?.origem_padrao && origem !== st.origem_padrao && (
            <button
              type="button"
              className="btn"
              onClick={() => setOrigem(st.origem_padrao)}
            >
              Restaurar canal padrão
            </button>
          )}
        </div>
      </form>
    </div>
  );
};
