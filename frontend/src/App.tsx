import React, { useEffect, useState } from "react";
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
  Sliders,
  Sparkles,
  UploadCloud,
  Warehouse,
  X,
} from "lucide-react";
import { chamar, invalidarCacheCliente, type StatusAtualizacao } from "./api/ponte";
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
  const [recolhida, setRecolhida] = useState(false);
  const [, setStatus] = useState("");
  const [erroPopup, setErroPopup] = useState<ErroMapeado | null>(null);
  const [bancoPath, setBancoPath] = useState("");
  const [versao, setVersao] = useState("1.0.0");
  const [statusUpd, setStatusUpd] = useState<StatusAtualizacao | null>(null);
  const [atualizandoDados, setAtualizandoDados] = useState(false);
  const [chaveRefresh, setChaveRefresh] = useState(0);

  const atualizarInformacoes = async () => {
    if (atualizandoDados) return;
    setAtualizandoDados(true);
    try {
      await chamar("recarregar_dados");
      invalidarCacheCliente();
      setChaveRefresh((v) => v + 1);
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
              onClick={() => setAba(item.id)}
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
            {temUpdate && (
              <button
                type="button"
                className="update-pill"
                onClick={() => setAba("sobre")}
              >
                <Sparkles size={14} />
                Nova versão v{statusUpd?.versao_remota} disponível
              </button>
            )}
          </div>
        </header>

        <main className="page-scroll">
          {aba === "painel" && <PaginaPainel key={`painel-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "produtos" && <PaginaProdutos key={`produtos-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "importacao" && <PaginaImportacao key={`importacao-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "reposicao" && <PaginaReposicao key={`reposicao-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "normas" && <PaginaNormas key={`normas-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "posicoes" && <PaginaPosicoes key={`posicoes-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "giro" && <PaginaGiro key={`giro-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "relatorios" && <PaginaRelatorios key={`relatorios-${chaveRefresh}`} aoStatus={setStatus} />}
          {aba === "sobre" && (
            <PaginaSobre
              key={`sobre-${chaveRefresh}`}
              statusAtual={statusUpd}
              aoAtualizarStatus={setStatusUpd}
              aoStatus={setStatus}
            />
          )}
        </main>
      </div>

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
