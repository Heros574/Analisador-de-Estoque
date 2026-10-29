import React, { useEffect, useState } from "react";
import { Database, Download, FolderOpen, HardDrive } from "lucide-react";
import { chamar } from "../api/ponte";

interface InfoSistema {
  titulo: string;
  versao: string;
  banco: string;
  dados: string;
  backups: string;
  exportacoes: string;
  logs: string;
}

interface BackupItem {
  nome: string;
  data: string;
  tamanho: string;
}

export const PaginaRelatorios: React.FC<{ aoStatus: (m: string) => void }> = ({ aoStatus }) => {
  const [info, setInfo] = useState<InfoSistema | null>(null);
  const [backups, setBackups] = useState<BackupItem[]>([]);

  const carregar = async () => {
    try {
      const [i, b] = await Promise.all([
        chamar<InfoSistema>("info_sistema"),
        chamar<BackupItem[]>("listar_backups"),
      ]);
      setInfo(i);
      setBackups(b);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  useEffect(() => {
    carregar();
  }, []);

  const exportar = async (tipo: string) => {
    try {
      const res = await chamar<{ cancelado: boolean; caminho: string }>(
        "exportar_com_dialogo",
        { tipo }
      );
      if (!res.cancelado) aoStatus(`Exportado: ${res.caminho}`);
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const criarBackup = async () => {
    try {
      const res = await chamar<{ nome: string; caminho: string }>("criar_backup");
      aoStatus(`Backup criado: ${res.nome}`);
      await carregar();
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  const abrirPastaBackups = async () => {
    try {
      await chamar("abrir_pasta_backups");
    } catch (e) {
      aoStatus((e as Error).message);
    }
  };

  return (
    <div className="page-stack">
      <div className="graficos-grid">
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Exportações</h3>
              <div className="cartao-subtitulo">
                Planilhas Excel (.xlsx) ou arquivos .csv
              </div>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <button className="btn" onClick={() => exportar("reposicao")}>
              <Download size={15} /> Exportar Controle de Reposição (.xlsx/.csv)
            </button>
            <button className="btn" onClick={() => exportar("consolidado")}>
              <Download size={15} /> Exportar Consolidação de Posições (.xlsx/.csv)
            </button>
            <button className="btn" onClick={() => exportar("produtos")}>
              <Download size={15} /> Exportar Produtos (.xlsx/.csv)
            </button>
          </div>
        </div>

        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">Backup e Restauração</h3>
              <div className="cartao-subtitulo">{info?.backups}</div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="btn btn-primario" onClick={criarBackup}>
              <Database size={15} /> Criar backup do banco
            </button>
            <button className="btn" onClick={abrirPastaBackups}>
              <FolderOpen size={15} /> Abrir pasta de backups
            </button>
          </div>
          <div
            style={{
              marginTop: 6,
              maxHeight: 160,
              overflowY: "auto",
              border: "1px solid var(--cinza-borda)",
              borderRadius: 6,
              padding: 8,
              background: "var(--cinza-fundo)",
              fontSize: 12.5,
            }}
          >
            {backups.length === 0 ? (
              <div style={{ color: "var(--cinza-suave)" }}>Nenhum backup criado ainda.</div>
            ) : (
              backups.map((b) => (
                <div
                  key={b.nome}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    padding: "4px 4px",
                    borderBottom: "1px solid var(--cinza-borda)",
                  }}
                >
                  <strong>{b.nome}</strong>
                  <span style={{ color: "var(--cinza-suave)" }}>
                    {b.data} • {b.tamanho}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {info && (
        <div className="cartao">
          <div className="cartao-header">
            <div>
              <h3 className="cartao-titulo">
                <HardDrive size={16} style={{ verticalAlign: "-2px", marginRight: 6 }} />
                Informações do Sistema
              </h3>
            </div>
          </div>
          <div className="resumo-chips">
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Versão</div>
              <div className="resumo-chip-valor">v{info.versao}</div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Banco SQLite</div>
              <div className="resumo-chip-valor" style={{ fontSize: 12, wordBreak: "break-all" }}>
                {info.banco}
              </div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Diretório de dados</div>
              <div className="resumo-chip-valor" style={{ fontSize: 12, wordBreak: "break-all" }}>
                {info.dados}
              </div>
            </div>
            <div className="resumo-chip">
              <div className="resumo-chip-rotulo">Exportações / Logs</div>
              <div className="resumo-chip-valor" style={{ fontSize: 12, wordBreak: "break-all" }}>
                {info.exportacoes}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
