import { useState } from "react";
import { download } from "./client";

export type SummaryTable = {
  dataset: string;
  column: string;
  operation: string;
  total_groups: number;
  points: { label: string; value: number; count: number }[];
};
export function Analysis({ table, ar }: { table: SummaryTable; ar: boolean }) {
  const [grid, setGrid] = useState(false);
  const { points, dataset, column, operation, total_groups } = table;
  const min = Math.min(0, ...points.map((p) => p.value)),
    max = Math.max(0, ...points.map((p) => p.value)),
    span = max - min || 1;
  const zero = 100 * (-min / span);
  function csv() {
    const rows = points.map((p) => {
      const label = (/^[\s]*[+=@-]/.test(p.label) ? "'" : "") + p.label;
      return ['"' + label.replaceAll('"', '""') + '"', p.value, p.count].join(
        ",",
      );
    });
    download(
      "Astra-data.csv",
      "\ufeffGroup,Value,Count\r\n" + rows.join("\r\n"),
      "text/csv",
    );
  }
  return (
    <figure className="analysis">
      <figcaption dir="auto">
        {dataset} · {operation} ({column})
      </figcaption>
      {grid ? (
        <div className="wide">
          <table>
            <thead>
              <tr>
                <th>{ar ? "المجموعة" : "Group"}</th>
                <th>{ar ? "القيمة" : "Value"}</th>
                <th>{ar ? "العدد" : "Count"}</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p, i) => (
                <tr key={i}>
                  <td dir="auto">{p.label}</td>
                  <td dir="ltr">{p.value}</td>
                  <td>{p.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        points.map((p, i) => (
          <div key={i} className="plot" dir="ltr">
            <span dir="auto">{p.label}</span>
            <div aria-hidden>
              <i style={{ left: zero + "%" }} />
              <b
                style={{
                  left: Math.min(zero, 100 * ((p.value - min) / span)) + "%",
                  width: 100 * Math.abs(p.value / span) + "%",
                }}
              />
            </div>
            <strong>{p.value}</strong>
          </div>
        ))
      )}
      {total_groups > points.length && (
        <small>
          {ar ? "المعروض" : "Showing"} {points.length} / {total_groups}
        </small>
      )}
      <div className="chips">
        <button onClick={() => setGrid(!grid)}>
          {grid
            ? ar
              ? "رسم بياني"
              : "Chart"
            : ar
              ? "عرض الجدول"
              : "Show table"}
        </button>
        <button onClick={csv}>CSV</button>
      </div>
    </figure>
  );
}
