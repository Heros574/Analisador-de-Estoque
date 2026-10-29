import React, { useEffect, useState } from "react";
import {
  BarChart3,
  Boxes,
  FileDown,
  LayoutDashboard,
  Menu,
  Package,
  RefreshCcw,
  Sliders,
  Sparkles,
  UploadCloud,
  Warehouse,
} from "lucide-react";
import { chamar, type StatusAtualizacao } from "./api/ponte";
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
  const [status, setStatus] = useState("");
  const [bancoPath, setBancoPath] = useState("");
  const [versao, setVersao] = useState("1.0.0");
  const [statusUpd, setStatusUpd] = useState<StatusAtualizacao | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const info = await chamar<{ banco: string; versao: string }>("info_sistema");
        setBancoPath(info.banco);
        setVersao(info.versao);
        const st = await chamar<StatusAtualizacao>("status_atualizacao");
        setStatusUpd(st);
        if (st.verificar_ao_iniciar) {
          await chamar<StatusAtualizacao>("verificar_atualizacao", {
            em_background: true,
          });
          setTimeout(async () => {
            try {
              const ver = await chamar<StatusAtualizacao>("status_atualizacao");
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
            {aba !== "painel" && status && status !== "Pronto." && (
              <div className="status-pill" title={status}>
                {status}
              </div>
            )}
          </div>
        </header>

        <main className="page-scroll">
          {aba === "painel" && <PaginaPainel aoStatus={setStatus} />}
          {aba === "produtos" && <PaginaProdutos aoStatus={setStatus} />}
          {aba === "importacao" && <PaginaImportacao aoStatus={setStatus} />}
          {aba === "reposicao" && <PaginaReposicao aoStatus={setStatus} />}
          {aba === "normas" && <PaginaNormas aoStatus={setStatus} />}
          {aba === "posicoes" && <PaginaPosicoes aoStatus={setStatus} />}
          {aba === "giro" && <PaginaGiro aoStatus={setStatus} />}
          {aba === "relatorios" && <PaginaRelatorios aoStatus={setStatus} />}
          {aba === "sobre" && (
            <PaginaSobre
              statusAtual={statusUpd}
              aoAtualizarStatus={setStatusUpd}
              aoStatus={setStatus}
            />
          )}
        </main>
      </div>
    </div>
  );
};
