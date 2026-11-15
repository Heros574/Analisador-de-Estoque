import type { Celula } from "../types";

interface TabelaProps {
  colunas: string[];
  linhas: Celula[][];
  alturaMax?: number;
}

export function Tabela({ colunas, linhas, alturaMax = 400 }: TabelaProps) {
  return (
    <div className="tabela-wrap" style={{ maxHeight: alturaMax, overflow: "auto" }}>
      <table className="tabela">
        <thead>
          <tr>
            {colunas.map((c, i) => (
              <th key={i}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {linhas.map((linha, rIdx) => (
            <tr key={rIdx}>
              {linha.map((cel, cIdx) => (
                <td key={cIdx} className={cel.tom ? `tom-${cel.tom}` : ""}>
                  {cel.t}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}