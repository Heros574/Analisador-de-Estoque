import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Boxes,
  FileDown,
  LayoutDashboard,
  Menu,
  Package,
  RefreshCcw,
  RefreshCw,
  Settings,
  Sliders,
  Sparkles,
  UploadCloud,
  Warehouse,
  X,
} from "lucide-react";
import {
  chamar,
  definirArredondamentoVisualCliente,
  invalidarCacheCliente,
  type StatusAtualizacao,
} from "./api/ponte";
import { registrarOuvinteErro, type ErroMapeado } from "./utils/erros";
import { PaginaPainel } from "./pages/Painel";
import { PaginaProdutos } from "./pages/Produtos";
import { PaginaImportacao } from "./pages/Importacao";
import { PaginaReposicao } from "./pages/Reposicao";
import { PaginaNormas } from "./pages/Normas";
import { PaginaPosicoes } from "./pages/Posicoes";
import { PaginaGiro } from "./pages/Giro";
import { PaginaRelatorios } from "./pages/Relatorios";
import { PaginaSobre } from "./pages/Sobre";

type AbaId =
  | "painel"
  | "produtos"
  | "importacao"
  | "reposicao"
  | "normas"
  | "posicoes"
  | "giro"
  | "relatorios"
  | "sobre";

interface ItemMenu {
  id: AbaId;
  rotulo: string;
  titulo: string;
  subtitulo: string;
  icone: React.ReactNode;
}

const MENU: ItemMenu[] = [
  {
    id: "painel",
    rotulo: "Painel",
    titulo: "Painel",
    subtitulo: "",
    icone: <LayoutDashboard size={18} className="nav-icon" />,
  },
  {
    id: "produtos",
    rotulo: "Produtos",
    titulo: "Produtos",
    subtitulo: "Cadastro e edição manual dos produtos do estoque",
    icone: <Package size={18} className="nav-icon" />,
  },
  {
    id: "importacao",
    rotulo: "Importação",
    titulo: "Importação",
    subtitulo:
      "Carga da planilha Excel ou do estoque virtual Sankhya, com prévia e controle de conflitos",
    icone: <UploadCloud size={18} className="nav-icon" />,
  },
  {
    id: "reposicao",
    rotulo: "Reposição",
    titulo: "Controle de Reposição",
    subtitulo: "Cálculos conforme regras da planilha (validados)",
    icone: <RefreshCcw size={18} className="nav-icon" />,
  },
  {
    id: "normas",
    rotulo: "Normas",
    titulo: "Normas de Transferência / Paletização",
    subtitulo: "Configuração da norma efetivamente usada no cálculo de reposição",
    icone: <Sliders size={18} className="nav-icon" />,
  },
  {
    id: "posicoes",
    rotulo: "Posições/Capacidade",
    titulo: "Posições e Capacidade",
    subtitulo: "Consolidação por posição (atual x projetado) a partir das regras",
    icone: <Warehouse size={18} className="nav-icon" />,
  },
  {
    id: "giro",
    rotulo: "Giro/ABC",
    titulo: "Giro e ABC",
    subtitulo: "Classificação ABC por venda média/mês (ordem decrescente)",
    icone: <BarChart3 size={18} className="nav-icon" />,
  },
  {
    id: "relatorios",
    rotulo: "Relatórios/Backup",
    titulo: "Relatórios, Exportação e Backup",
    subtitulo: "Exportação de dados, cópias de segurança e informações do sistema",
    icone: <FileDown size={18} className="nav-icon" />,
  },
  {
    id: "sobre",
    rotulo: "Atualizações",
    titulo: "Atualizações e Versão",
    subtitulo: "Verificação de novas versões, download validado e canal de atualização",
    icone: <Boxes size={18} className="nav-icon" />,
  },
];

export const App: React.FC = () => {
  const [aba, setAba] = useState<AbaId>("painel");
  const [abasVisitadas, setAbasVisitadas] = useState<Set<AbaId>>(() => new Set<AbaId>(["painel"]));
  const [recolhida, setRecolhida] = useState(false);
  const [, setStatus] = useState("");
  const [erroPopup, setErroPopup] = useState<ErroMapeado | null>(null);
  const [bancoPath, setBancoPath] = useState("");
  const [versao, setVersao] = useState("1.0.0");
  const [statusUpd, setStatusUpd] = useState<StatusAtualizacao | null>(null);
  const [atualizandoDados, setAtualizandoDados] = useState(false);
  const [chaveRefresh, setChaveRefresh] = useState(0);
  const [configAberta, setConfigAberta] = useState(false);
  const [arredondamentoVisual, setArredondamentoVisual] = useState(false);
  const [salvandoConfig, setSalvandoConfig] = useState(false);

  const selecionarAba = useCallback((nova: AbaId) => {
    setAba(nova);
    setAbasVisitadas((prev) => {
      if (prev.has(nova)) return prev;
      const prox = new Set(prev);
      prox.add(nova);
      return prox;
    });
  }, []);

  const recarregarAbas = useCallback(() => {
    setAbasVisitadas(new Set<AbaId>([aba]));
    setChaveRefresh((v) => v + 1);
  }, [aba]);

  const atualizarInformacoes = async () => {
    if (atualizandoDados) return;
    setAtualizandoDados(true);
    try {
      await chamar("recarregar_dados");
      invalidarCacheCliente();
      recarregarAbas();
    } catch {
      /* erro já exibido pelo pop-up global */
    } finally {
      setAtualizandoDados(false);
    }
  };

  useEffect(() => {
    return registrarOuvinteErro((err) => {
      setErroPopup(err);
    });
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const info = await chamar<{ banco: string; versao: string }>("info_sistema", {}, { silencioso: true });
        setBancoPath(info.banco);
        setVersao(info.versao);
        const st = await chamar<StatusAtualizacao>("status_atualizacao", {}, { silencioso: true });
        setStatusUpd(st);
        try {
          const cfg = await chamar<{ arredondamento_visual?: boolean }>("obter_configuracao_visual", {}, { silencioso: true });
          const ativo = Boolean(cfg?.arredondamento_visual);
          const anterior = definirArredondamentoVisualCliente(ativo);
          setArredondamentoVisual(ativo);
          if (ativo !== anterior) {
            setChaveRefresh((v) => v + 1);
          }
        } catch {
          /* ignora */
        }
        if (st.verificar_ao_iniciar) {
          await chamar<StatusAtualizacao>(
            "verificar_atualizacao",
            { em_background: true },
            { silencioso: true }
          );
          setTimeout(async () => {
            try {
              const ver = await chamar<StatusAtualizacao>("status_atualizacao", {}, { silencioso: true });
              setStatusUpd(ver);
            } catch {
              /* ignora */
            }
          }, 1500);
        }
      } catch {
        /* silencioso se sem rede no boot */
      }
    })();
  }, []);

  const itemAtivo = MENU.find((m) => m.id === aba) || MENU[0];
  const temUpdate =
    statusUpd?.estado === "disponivel" || statusUpd?.estado === "pronto";

  return (
    <div className="app-shell">
      {/* Barra lateral */}
      <aside className={`sidebar ${recolhida ? "recolhida" : ""}`}>
        <div className="sidebar-header">
          <div className="logo-chip">
            <img src="./logo.png" alt="Logotipo" />
          </div>
          {!recolhida && (
            <>
              <div className="brand-title">Gestão de Estoque</div>
              <div className="brand-sub">Desktop • v{versao}</div>
            </>
          )}
        </div>

        <nav className="sidebar-nav">
          {MENU.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-btn ${aba === item.id ? "ativo" : ""}`}
              title={recolhida ? item.rotulo : undefined}
              onClick={() => selecionarAba(item.id)}
            >
              {item.icone}
              {!recolhida && <span>{item.rotulo}</span>}
              {item.id === "sobre" && temUpdate && <span className="nav-badge-dot" />}
            </button>
          ))}
        </nav>

        {!recolhida && bancoPath && (
          <div className="sidebar-footer" title={bancoPath}>
            {bancoPath}
          </div>
        )}
      </aside>

      {/* Área principal */}
      <div className="main-area">
        <header className="topbar">
          <button
            type="button"
            className="btn-sidebar-toggle"
            title={recolhida ? "Expandir a navegação" : "Recolher a navegação"}
            onClick={() => setRecolhida((v) => !v)}
          >
            <Menu size={18} />
          </button>

          <div className="topbar-titles">
            <div className="topbar-title">{itemAtivo.titulo}</div>
            {itemAtivo.subtitulo && (
              <div className="topbar-subtitle">{itemAtivo.subtitulo}</div>
            )}
          </div>

          <div className="topbar-right">
            <button
              type="button"
              className="btn"
              onClick={atualizarInformacoes}
              disabled={atualizandoDados}
              title="Atualizar informações do sistema"
              data-testid="btn-atualizar-topo"
              style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
            >
              <RefreshCw size={15} className={atualizandoDados ? "spin" : undefined} />
              <span>{atualizandoDados ? "Atualizando…" : "Atualizar"}</span>
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setConfigAberta(true)}
              title="Configurações de exibição"
              aria-label="Abrir configurações de exibição"
              data-testid="btn-config-visual"
            >
              <Settings size={16} />
            </button>
            {temUpdate && (
              <button
                type="button"
                className="update-pill"
                onClick={() => selecionarAba("sobre")}
              >
                <Sparkles size={14} />
                Nova versão v{statusUpd?.versao_remota} disponível
              </button>
            )}
          </div>
        </header>

        <main className="page-scroll">
          {abasVisitadas.has("painel") && (
            <div style={{ display: aba === "painel" ? "block" : "none" }}>
              <PaginaPainel key={`painel-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("produtos") && (
            <div style={{ display: aba === "produtos" ? "block" : "none" }}>
              <PaginaProdutos key={`produtos-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("importacao") && (
            <div style={{ display: aba === "importacao" ? "block" : "none" }}>
              <PaginaImportacao key={`importacao-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("reposicao") && (
            <div style={{ display: aba === "reposicao" ? "block" : "none" }}>
              <PaginaReposicao key={`reposicao-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("normas") && (
            <div style={{ display: aba === "normas" ? "block" : "none" }}>
              <PaginaNormas key={`normas-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("posicoes") && (
            <div style={{ display: aba === "posicoes" ? "block" : "none" }}>
              <PaginaPosicoes key={`posicoes-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("giro") && (
            <div style={{ display: aba === "giro" ? "block" : "none" }}>
              <PaginaGiro key={`giro-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("relatorios") && (
            <div style={{ display: aba === "relatorios" ? "block" : "none" }}>
              <PaginaRelatorios key={`relatorios-${chaveRefresh}`} aoStatus={setStatus} />
            </div>
          )}
          {abasVisitadas.has("sobre") && (
            <div style={{ display: aba === "sobre" ? "block" : "none" }}>
              <PaginaSobre
                key={`sobre-${chaveRefresh}`}
                statusAtual={statusUpd}
                aoAtualizarStatus={setStatusUpd}
                aoStatus={setStatus}
              />
            </div>
          )}
        </main>
      </div>

      {/* Pop-up de configurações de exibição */}
      {configAberta && (
        <div className="modal-backdrop" onClick={() => !salvandoConfig && setConfigAberta(false)}>
          <div
            className="modal-card modal-alerta"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="titulo-config-visual"
            data-testid="popup-config-visual"
          >
            <div className="modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Settings size={20} color="var(--marca)" />
                <h3 id="titulo-config-visual" className="cartao-titulo">
                  Configurações de exibição
                </h3>
              </div>
              <button
                type="button"
                className="btn"
                onClick={() => !salvandoConfig && setConfigAberta(false)}
                aria-label="Fechar configurações"
              >
                <X size={16} />
              </button>
            </div>
            <div className="modal-body" style={{ padding: "18px 22px" }}>
              <div className="config-toggle-row">
                <span id="label-arredondamento-visual" className="config-toggle-label">
                  Arredondamento visual de valores
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={arredondamentoVisual}
                  aria-labelledby="label-arredondamento-visual"
                  disabled={salvandoConfig}
                  className={`toggle-switch ${arredondamentoVisual ? "ativo" : ""}`}
                  onClick={async () => {
                    const novo = !arredondamentoVisual;
                    setArredondamentoVisual(novo);
                    setSalvandoConfig(true);
                    try {
                      await chamar("configurar_arredondamento_visual", { ativo: novo });
                      definirArredondamentoVisualCliente(novo);
                      invalidarCacheCliente();
                      recarregarAbas();
                    } catch {
                      setArredondamentoVisual(!novo);
                      definirArredondamentoVisualCliente(!novo);
                    } finally {
                      setSalvandoConfig(false);
                    }
                  }}
                  data-testid="toggle-arredondamento-visual"
                >
                  <span className="toggle-switch-thumb" />
                </button>
              </div>
            </div>
            <div className="modal-footer">
              <button type="button" className="btn btn-primario" onClick={() => setConfigAberta(false)} disabled={salvandoConfig}>
                Fechar
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Pop-up global de erro com código mapeado */}

      {erroPopup && (
        <div className="modal-backdrop" onClick={() => setErroPopup(null)}>
          <div
            className="modal-card modal-alerta"
            onClick={(e) => e.stopPropagation()}
            role="alertdialog"
            aria-modal="true"
            data-testid="popup-erro-sistema"
          >
            <div className="modal-header" style={{ background: "var(--vermelho-claro)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <AlertTriangle size={20} color="var(--vermelho)" />
                <div>
                  <h3 className="cartao-titulo" style={{ color: "var(--vermelho)" }}>
                    {erroPopup.titulo}
                  </h3>
                  <div
                    style={{
                      display: "inline-block",
                      marginTop: 4,
                      fontSize: 11.5,
                      fontFamily: "monospace",
                      fontWeight: 700,
                      color: "var(--vermelho)",
                      background: "var(--branco)",
                      border: "1px solid var(--vermelho)",
                      borderRadius: 5,
                      padding: "1px 8px",
                    }}
                    data-testid="popup-erro-codigo"
                  >
                    Código: {erroPopup.codigo}
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="btn"
                onClick={() => setErroPopup(null)}
                aria-label="Fechar alerta de erro"
              >
                <X size={16} />
              </button>
            </div>
            <div className="modal-body" style={{ padding: "18px 22px" }}>
              <p style={{ margin: 0, fontSize: 13.5, color: "var(--cinza-texto)", lineHeight: 1.5 }}>
                {erroPopup.mensagem}
              </p>
              {erroPopup.detalheTecnico && erroPopup.detalheTecnico !== erroPopup.mensagem && (
                <div
                  style={{
                    fontSize: 11.5,
                    fontFamily: "monospace",
                    color: "var(--cinza-suave)",
                    background: "var(--cinza-fundo)",
                    border: "1px solid var(--cinza-borda)",
                    borderRadius: 6,
                    padding: "8px 10px",
                    wordBreak: "break-word",
                  }}
                >
                  {erroPopup.detalheTecnico}
                </div>
              )}
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-primario"
                onClick={() => setErroPopup(null)}
              >
                Entendi
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
