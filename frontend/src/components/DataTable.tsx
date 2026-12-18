import { useMemo, useState } from "react";
import type { ReactNode } from "react";

export interface ColumnDef<T extends Record<string, unknown>> {
  key: string;
  label: string;
  numeric?: boolean;
  decimals?: number;
  suffix?: string;
  render?: (row: T) => ReactNode;
}

interface DataTableProps<T extends Record<string, unknown>> {
  rows: T[];
  columns?: ColumnDef<T>[];
  maxHeight?: number;
}

export function DataTable<T extends Record<string, unknown>>({ rows, columns, maxHeight }: DataTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortAsc, setSortAsc] = useState(false);

  const cols: ColumnDef<T>[] = useMemo(() => {
    if (columns && columns.length > 0) return columns;
    if (!rows || rows.length === 0) return [];
    return Object.keys(rows[0]).map((k) => ({
      key: k,
      label: k,
      numeric: typeof rows[0][k] === "number",
    }));
  }, [columns, rows]);

  const sortedRows = useMemo(() => {
    if (!sortKey) return rows;
    return [...rows].sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      if (typeof av === "number" && typeof bv === "number") {
        return sortAsc ? av - bv : bv - av;
      }
      return sortAsc ? String(av).localeCompare(String(bv)) : String(bv).localeCompare(String(av));
    });
  }, [rows, sortKey, sortAsc]);

  if (!rows || rows.length === 0) {
    return (
      <div className="panel" style={{ color: "var(--color-muted)", fontSize: "var(--text-sm)" }}>
        No records available for this selection.
      </div>
    );
  }

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortAsc(!sortAsc);
    } else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  return (
    <div className="table-wrap" style={maxHeight ? { maxHeight, overflowY: "auto" } : undefined}>
      <table className="data-table">
        <thead>
          <tr>
            {cols.map((col) => (
              <th
                key={col.key}
                className={col.numeric ? "is-num" : undefined}
                onClick={() => handleSort(col.key)}
                title="Click to sort"
              >
                {col.label}
                {sortKey === col.key ? (sortAsc ? " (asc)" : " (desc)") : ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortedRows.map((row, idx) => (
            <tr key={idx}>
              {cols.map((col) => {
                const raw = row[col.key];
                let content: ReactNode;
                if (col.render) {
                  content = col.render(row);
                } else if (raw === null || raw === undefined) {
                  content = "-";
                } else if (typeof raw === "number") {
                  const formatted =
                    col.decimals !== undefined
                      ? raw.toLocaleString(undefined, {
                          minimumFractionDigits: col.decimals,
                          maximumFractionDigits: col.decimals,
                        })
                      : Number.isInteger(raw)
                      ? raw.toLocaleString()
                      : raw.toFixed(3);
                  content = `${formatted}${col.suffix ?? ""}`;
                } else {
                  content = String(raw);
                }
                return (
                  <td key={col.key} className={col.numeric ? "is-num" : undefined}>
                    {content}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
