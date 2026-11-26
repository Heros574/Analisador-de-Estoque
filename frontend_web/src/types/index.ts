export interface Celula {
  t: string;
  v?: number | null;
  tom?: "perigo" | "aviso" | "ok";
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

export interface FaixaAtualizacao {
  quando: string;
  detalhe: string;
  produtos: string;
  produtos_bruto: number;
  vazio: boolean;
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
  faixa: FaixaAtualizacao;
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
  top_vendas: {
    codigo: string;
    nome: string;
    valor: number;
    valor_fmt: string;
    classe?: string;
  }[];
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
}

export interface RopItem {
  codigo: string;
  descricao: string;
  estoque_atual: number;
  rop_calculado: number;
  abaixo_rop: boolean;
  acima_rop: boolean;
  deficit: number;
  status: string;
}

export interface RopAnalise {
  ativo: boolean;
  produtos_abaixo: number;
  produtos_acima: number;
  deficit_total: number;
  itens: RopItem[];
  rop_estimado: number;
  criterio: string;
}

export interface ConsumoItem {
  codigo: string;
  descricao: string;
  qtd_vendida_trimestre: number;
  media_diaria: number;
  desvio_padrao: number;
  coeficiente_variacao: number;
  cobertura_dias: number;
  status: string;
}

export interface ConsumoAnalise {
  ativo: boolean;
  media_diaria_geral: number;
  qtd_total_vendida: number;
  produtos_sem_historico: number;
  produtos_necessitam_reposicao: number;
  itens: ConsumoItem[];
}