const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";

const METODOS_CACHEAVEIS = new Set([
  "info_sistema",
  "painel",
  "detalhe_indicador",
  "categoria_abc",
  "listar_produtos",
  "normas",
  "posicoes",
  "giro",
  "rop_analise",
  "consumo_analise",
  "vendas_por_grupo",
  "vendas_por_linha",
]);

const cacheLeitura = new Map<string, any>();

export async function chamar<T = any>(
  metodo: string,
  args: Record<string, any> = {}
): Promise<T> {
  const chaveCache = `${metodo}:${JSON.stringify(args)}`;

  if (
    METODOS_CACHEAVEIS.has(metodo) &&
    !args.forcar &&
    cacheLeitura.has(chaveCache)
  ) {
    return cacheLeitura.get(chaveCache) as T;
  }

  const url = `${API_BASE}/${metodo}`;
  const qs = new URLSearchParams(
    Object.entries(args).filter(([, v]) => v !== undefined && v !== "")
  );
  const finalUrl = `${url}?${qs.toString()}`;

  const response = await fetch(finalUrl, {
    method: "GET",
    headers: { "Content-Type": "application/json" },
  });

  if (!response.ok) {
    const erroTexto = await response.text().catch(() => "");
    throw new Error(erroTexto || `Erro ao comunicar com a API (método: ${metodo}).`);
  }

  const parsed = await response.json();

  if (METODOS_CACHEAVEIS.has(metodo) && !args.forcar) {
    cacheLeitura.set(chaveCache, parsed);
  }

  return parsed as T;
}

export function invalidarCacheCliente(): void {
  cacheLeitura.clear();
}