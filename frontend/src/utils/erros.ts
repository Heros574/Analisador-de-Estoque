/**
 * Catálogo centralizado de códigos de erro mapeados para exibição em pop-up.
 *
 * Cada erro ocorrido no sistema é classificado em um código padronizado
 * (ex.: ERR-IMP-001, ERR-NET-001, ERR-DB-001) para facilitar suporte e diagnóstico.
 */

export interface ErroMapeado {
  codigo: string;
  titulo: string;
  mensagem: string;
  detalheTecnico?: string;
}

type OuvinteErro = (erro: ErroMapeado) => void;

const ouvintes = new Set<OuvinteErro>();

export function registrarOuvinteErro(ouvinte: OuvinteErro): () => void {
  ouvintes.add(ouvinte);
  return () => {
    ouvintes.delete(ouvinte);
  };
}

function textoNormalizado(valor: string): string {
  return (valor || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export function mapearErroSistema(
  erro: unknown,
  contexto?: string
): ErroMapeado {
  const bruto =
    erro instanceof Error
      ? erro.message
      : typeof erro === "string"
      ? erro
      : "Ocorreu um erro inesperado.";
  const msg = bruto.trim() || "Ocorreu um erro inesperado.";
  const norm = textoNormalizado(msg);
  const ctx = textoNormalizado(contexto || "");

  // --- Comunicação com a ponte (QWebChannel) ---
  if (norm.includes("qwebchannel") || norm.includes("ponte") || norm.includes("comunicar com o aplicativo")) {
    return {
      codigo: "ERR-COM-001",
      titulo: "Falha de comunicação interna",
      mensagem: "Não foi possível comunicar com o motor do aplicativo. Tente reiniciar o programa.",
      detalheTecnico: msg,
    };
  }

  // --- Rede / Timeout ---
  if (
    norm.includes("falha de rede") ||
    norm.includes("timed out") ||
    norm.includes("timeout") ||
    norm.includes("getaddrinfo") ||
    norm.includes("connection") ||
    norm.includes("urlopen") ||
    norm.includes("http 502") ||
    norm.includes("http 503") ||
    norm.includes("http 504")
  ) {
    return {
      codigo: "ERR-NET-001",
      titulo: "Falha de conexão com o servidor",
      mensagem: "Não foi possível conectar ao servidor ou a operação excedeu o tempo limite. Verifique sua internet e tente novamente.",
      detalheTecnico: msg,
    };
  }

  // --- Autenticação e Permissão ---
  if (
    norm.includes("jwt") ||
    norm.includes("token") ||
    norm.includes("sessao") ||
    norm.includes("autentic") ||
    norm.includes("http 401")
  ) {
    return {
      codigo: "ERR-AUTH-001",
      titulo: "Sessão expirada",
      mensagem: "Sua sessão expirou ou as credenciais são inválidas. Faça login novamente.",
      detalheTecnico: msg,
    };
  }

  if (
    norm.includes("permiss") ||
    norm.includes("42501") ||
    norm.includes("http 403") ||
    norm.includes("insufficient_privilege") ||
    norm.includes("rls")
  ) {
    return {
      codigo: "ERR-AUTH-002",
      titulo: "Acesso negado",
      mensagem: "Seu usuário não possui permissão para realizar esta operação.",
      detalheTecnico: msg,
    };
  }

  // --- Importação de planilhas ---
  if (norm.includes("arquivo nao encontrado") || norm.includes("no such file")) {
    return {
      codigo: "ERR-IMP-001",
      titulo: "Arquivo não encontrado",
      mensagem: "O arquivo selecionado não foi localizado ou foi movido. Selecione novamente.",
      detalheTecnico: msg,
    };
  }

  if (norm.includes("formato nao suportado") || norm.includes("exige um arquivo excel")) {
    return {
      codigo: "ERR-IMP-002",
      titulo: "Formato de arquivo inválido",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  if (
    norm.includes("mas o seletor esta em") ||
    norm.includes("nao possui o formato de") ||
    norm.includes("padrao sankhya nao reconhecido")
  ) {
    return {
      codigo: "ERR-IMP-003",
      titulo: "Tipo de planilha incompatível",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  if (
    norm.includes("hash duplicado") ||
    norm.includes("arquivo ja importado")
  ) {
    return {
      codigo: "ERR-IMP-005",
      titulo: "Planilha já importada",
      mensagem: "Esta planilha já foi importada anteriormente no sistema.",
      detalheTecnico: msg,
    };
  }

  if (
    norm.includes("empresa nao resolvida") ||
    norm.includes("parceiro nao resolvido") ||
    norm.includes("parceiro nao informado")
  ) {
    return {
      codigo: "ERR-IMP-006",
      titulo: "Referência cadastral ausente na importação",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  if (
    norm.includes("nao foi possivel abrir o arquivo") ||
    norm.includes("erro ao ler os dados") ||
    norm.includes("aba ") ||
    norm.includes("planilha") ||
    ctx.includes("import")
  ) {
    return {
      codigo: "ERR-IMP-004",
      titulo: "Erro na leitura ou validação da planilha",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  // --- Banco de dados / Integridade ---
  if (
    norm.includes("23505") ||
    norm.includes("23503") ||
    norm.includes("foreign key") ||
    norm.includes("unique") ||
    norm.includes("duplicate key") ||
    norm.includes("http 409")
  ) {
    return {
      codigo: "ERR-DB-001",
      titulo: "Conflito de integridade no banco de dados",
      mensagem: "Os dados enviados conflitam com registros existentes ou referências obrigatórias.",
      detalheTecnico: msg,
    };
  }

  if (
    norm.includes("sqlite") ||
    norm.includes("postgres") ||
    norm.includes("rpc_") ||
    norm.includes("http 500") ||
    norm.includes("erro 500")
  ) {
    return {
      codigo: "ERR-DB-002",
      titulo: "Erro interno no banco de dados",
      mensagem: "Ocorreu uma falha ao gravar ou consultar os dados no banco.",
      detalheTecnico: msg,
    };
  }

  // --- Exportação / Backup ---
  if (ctx.includes("export") || ctx.includes("backup") || norm.includes("exportar")) {
    return {
      codigo: "ERR-EXP-001",
      titulo: "Erro ao exportar ou gerar backup",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  // --- Atualização ---
  if (ctx.includes("atualiz") || norm.includes("atualizacao") || norm.includes("manifest")) {
    return {
      codigo: "ERR-UPD-001",
      titulo: "Erro na verificação ou download de atualização",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  // --- Validação de formulário / ação do usuário ---
  if (
    norm.includes("informe ") ||
    norm.includes("selecione ") ||
    norm.includes("escolha ") ||
    norm.includes("analise um arquivo") ||
    norm.includes("invalido") ||
    norm.includes("invalida")
  ) {
    return {
      codigo: "ERR-VAL-001",
      titulo: "Dados incompletos ou inválidos",
      mensagem: msg,
      detalheTecnico: msg,
    };
  }

  return {
    codigo: "ERR-SYS-999",
    titulo: "Erro inesperado no sistema",
    mensagem: msg,
    detalheTecnico: msg,
  };
}

export function notificarErroSistema(erro: unknown, contexto?: string): ErroMapeado {
  const mapeado = mapearErroSistema(erro, contexto);
  for (const cb of ouvintes) {
    try {
      cb(mapeado);
    } catch {
      /* ignora erro interno de ouvinte */
    }
  }
  return mapeado;
}
