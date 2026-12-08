/**
 * Cliente tipado para a PonteWeb (QWebChannel) com fallback em memória
 * quando aberto direto num navegador comum durante o desenvolvimento.
 */

export interface Celula {
  t: string;
  v?: number | null;
  tom?: "perigo" | "aviso" | "ok";
}

export interface TabelaDados {
  colunas: string[];
  linhas: Celula[][];
}

export interface IndicadorItem {
  chave: string;
  titulo: string;
  valor: string;
  valor_completo?: string;
  codigo?: string;
  unidade: string;
  legenda: string;
  tom: string;
  dica: string;
  destaque?: boolean;
  fracao?: number;
}

export interface RankingItem {
  posicao: number;
  nome: string;
  quantidade_vendida: number;
  valor_total_vendido: number;
  percentual: number;
  percentual_quantidade: number;
  percentual_valor: number;
}

export interface RankingMetrica {
  itens: RankingItem[];
  total: number;
  total_quantidade: number;
  total_valor: number;
  quantidade_itens: number;
}

export interface RankingClassificacao {
  quantidade: RankingMetrica;
  valor: RankingMetrica;
}

export interface RankingVendasCategorias {
  ativo: boolean;
  erro?: string | null;
  linhas: RankingClassificacao;
  grupos: RankingClassificacao;
}

export interface OcupacaoGalpao {
  ativo: boolean;
  sem_dados: boolean;
  capacidade_total: number;
  capacidade_piso: number;
  capacidade_gondolas: number;
  ocupado: number;
  disponivel: number;
  ocupado_grafico: number;
  disponivel_grafico: number;
  percentual_ocupado: number;
  percentual_disponivel: number;
  excedente: number;
  negativo: boolean;
  inconsistente: boolean;
  mensagem: string;
}

export interface DadosPainel {
  faixa: {
    quando: string;
    detalhe: string;
    produtos: string;
    produtos_bruto: number;
    vazio: boolean;
  };
  indicadores: IndicadorItem[];
  layout: {
    destaques: string[];
    fileiras: string[][];
  };
  criterio_abc?: "volume" | "valor";
  modo_2026?: boolean;
  ocupacao_galpao: OcupacaoGalpao;
  abc: { A: number; B: number; C: number };
  resumo_2026?: Record<string, unknown>;
  top_vendas: { codigo: string; nome: string; valor: number; valor_fmt: string; classe?: string }[];
  inconsistencias: string[];
}

export interface ResumoDetalheItem {
  rotulo: string;
  valor: string;
  bruto?: number;
  unidade?: string;
}

export interface DetalheIndicador {
  chave: string;
  titulo: string;
  valor: string;
  unidade: string;
  criterio: string;
  colunas: string[];
  linhas: Celula[][];
  resumo?: ResumoDetalheItem[];
  selecionados?: string[];
  cellTitulos?: string[];
}

export interface CandidatoCompraManual {
  codigo: string;
  descricao: string;
  classificacao: string;
  estoque: number;
  disponivel: number;
  estoque_seguranca: number;
  deficit_pallet: number;
  norma_transferencia: number;
  sugestao_pallet: number;
  sugestao_volumes: number;
  peso_total: number;
  volume_total: number;
  motivo: string;
  selecionado: boolean;
}

export interface RespostaCandidatosCompra {
  itens: CandidatoCompraManual[];
  selecionados: string[];
  total: number;
  criterio_abc: string;
}

export interface StatusAtualizacao {
  estado: "ocioso" | "verificando" | "atualizado" | "disponivel" | "baixando" | "pronto" | "instalando" | "erro";
  mensagem: string;
  versao_local: string;
  versao_remota: string | null;
  notas: string;
  publicado_em: string;
  obrigatoria: boolean;
  baixado: number;
  total: number | null;
  progresso: number | null;
  instalavel: boolean;
  falha_anterior: string | null;
  origem: string;
  origem_padrao: string;
  verificar_ao_iniciar: boolean;
}

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown };
    QWebChannel?: new (
      transport: unknown,
      callback: (channel: { objects: { ponte: PonteRemota } }) => void
    ) => void;
  }
}

interface PonteRemota {
  chamar(metodo: string, argsJson: string, cb?: (res: string) => void): string | Promise<string>;
}

let promessaPonte: Promise<PonteRemota | null> | null = null;

function obterPonte(): Promise<PonteRemota | null> {
  if (promessaPonte) return promessaPonte;
  promessaPonte = new Promise((resolve) => {
    if (window.qt?.webChannelTransport && window.QWebChannel) {
      new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
        resolve(channel.objects.ponte);
      });
    } else {
      resolve(null);
    }
  });
  return promessaPonte;
}

const METODOS_CACHEAVEIS = new Set([
  "info_sistema",
  "painel",
  "detalhe_indicador",
  "categoria_abc",
  "listar_produtos",
  "campos_produto",
  "estrategias_importacao",
  "historico_importacoes",
  "reposicao",
  "normas",
  "posicoes",
  "giro",
]);

const METODOS_MUTACAO = new Set([
  "definir_criterio_abc",
  "salvar_compra_manual",
  "confirmar_selecao_origem_compra",
  "remover_compra_sugerida",
  "salvar_produto",
  "excluir_produto",
  "aplicar_importacao",
  "apagar_importacoes",
  "salvar_norma",
]);

const cacheLeitura = new Map<string, unknown>();

export function invalidarCacheCliente(): void {
  cacheLeitura.clear();
}

export async function chamar<T = unknown>(
  metodo: string,
  args: Record<string, unknown> = {}
): Promise<T> {
  const payload = JSON.stringify(args);
  const chaveCache = `${metodo}:${payload}`;
  if (METODOS_CACHEAVEIS.has(metodo) && !args.forcar && cacheLeitura.has(chaveCache)) {
    return cacheLeitura.get(chaveCache) as T;
  }

  const ponte = await obterPonte();
  if (!ponte) {
    throw new Error(`Ponte QWebChannel indisponível (método: ${metodo}).`);
  }
  const bruto = await new Promise<string>((resolve) => {
    const r = ponte.chamar(metodo, payload, (res: string) => resolve(res));
    if (typeof r === "string") resolve(r);
    else if (r && typeof (r as Promise<string>).then === "function") {
      (r as Promise<string>).then(resolve);
    }
  });
  const parsed = JSON.parse(bruto) as { ok: boolean; dados?: T; erro?: string };
  if (!parsed.ok) {
    throw new Error(parsed.erro || "Erro ao comunicar com o aplicativo.");
  }
  if (METODOS_MUTACAO.has(metodo)) {
    cacheLeitura.clear();
  } else if (METODOS_CACHEAVEIS.has(metodo)) {
    if (args.forcar) {
      const { forcar: _forcar, ...argsBase } = args;
      cacheLeitura.set(`${metodo}:${JSON.stringify(argsBase)}`, parsed.dados);
    } else {
      cacheLeitura.set(chaveCache, parsed.dados);
    }
  }
  return parsed.dados as T;
}
