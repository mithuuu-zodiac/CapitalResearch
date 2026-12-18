import { useState } from "react";
import { Download, Eye, FileSpreadsheet, FileText, Save, Trash2 } from "lucide-react";
import { DataTable } from "../components/DataTable";
import type { AppPayload } from "../types";

interface ReportsViewProps {
  payload: AppPayload;
  isBusy: boolean;
  onAction: (action: string, data?: unknown) => void;
}

function downloadBase64File(b64: string, filename: string, mime: string): void {
  const byteChars = atob(b64);
  const byteNums = new Array(byteChars.length);
  for (let i = 0; i < byteChars.length; i++) {
    byteNums[i] = byteChars.charCodeAt(i);
  }
  const blob = new Blob([new Uint8Array(byteNums)], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function ReportsView({ payload, isBusy, onAction }: ReportsViewProps) {
  const { config, reports } = payload;
  const [label, setLabel] = useState(`${config.risk_appetite} ${config.horizon_years}Y (${config.tickers.length} tickers)`);
  const [selectedSnapId, setSelectedSnapId] = useState<number>(
    Number(reports.saved_snapshots[0]?.ID ?? 0)
  );

  return (
    <div>
      <div className="section-header" style={{ marginTop: 0 }}>
        <h2>Institutional research exports</h2>
        <span className="section-caption">Generate live Excel workbooks and PDF reports from the active dataset</span>
      </div>

      <section className="panel" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-sm)" }}>
        <button
          type="button"
          className="btn btn--primary"
          disabled={isBusy}
          onClick={() => onAction("build_reports", {})}
        >
          <FileSpreadsheet size={15} />
          <span>{isBusy ? "Compiling Reports..." : "Build Latest Excel and PDF Reports"}</span>
        </button>

        {reports.files_ready && reports.xlsx_b64 && (
          <button
            type="button"
            className="btn"
            onClick={() =>
              downloadBase64File(
                reports.xlsx_b64!,
                `banking_investment_analytics_${reports.filename_ts}.xlsx`,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              )
            }
          >
            <Download size={15} />
            <span>Download Excel (.xlsx)</span>
          </button>
        )}

        {reports.files_ready && reports.pdf_b64 && (
          <button
            type="button"
            className="btn"
            onClick={() =>
              downloadBase64File(
                reports.pdf_b64!,
                `banking_investment_report_${reports.filename_ts}.pdf`,
                "application/pdf"
              )
            }
          >
            <FileText size={15} />
            <span>Download PDF Report (.pdf)</span>
          </button>
        )}
      </section>

      <div className="section-header">
        <h2>Saved research snapshots (SQLite)</h2>
        <span className="section-caption">Persist configurations and Decision Engine outputs locally</span>
      </div>

      <section className="panel" style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "var(--space-sm)" }}>
        <div className="field" style={{ flex: "1 1 280px" }}>
          <label className="field-label" htmlFor="snap-label">
            Snapshot label
          </label>
          <input
            id="snap-label"
            className="input-control"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
          />
        </div>
        <button
          type="button"
          className="btn btn--primary"
          disabled={isBusy}
          onClick={() => onAction("save_snapshot", { label })}
        >
          <Save size={15} />
          <span>Save Snapshot to SQLite</span>
        </button>
      </section>

      <DataTable rows={reports.saved_snapshots} />

      {reports.saved_snapshots.length > 0 && (
        <section className="panel" style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "var(--space-sm)" }}>
          <div className="field" style={{ width: 220 }}>
            <label className="field-label">Select snapshot ID</label>
            <select
              className="select-control input-control--mono"
              value={selectedSnapId || Number(reports.saved_snapshots[0]?.ID)}
              onChange={(e) => setSelectedSnapId(Number(e.target.value))}
            >
              {reports.saved_snapshots.map((s) => (
                <option key={String(s.ID)} value={Number(s.ID)}>
                  #{String(s.ID)} - {String(s.Label)}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn"
            disabled={isBusy}
            onClick={() =>
              onAction("inspect_snapshot", {
                id: selectedSnapId || Number(reports.saved_snapshots[0]?.ID),
              })
            }
          >
            <Eye size={15} />
            <span>Inspect Snapshot</span>
          </button>
          <button
            type="button"
            className="btn"
            disabled={isBusy}
            onClick={() =>
              onAction("delete_snapshot", {
                id: selectedSnapId || Number(reports.saved_snapshots[0]?.ID),
              })
            }
          >
            <Trash2 size={15} />
            <span>Delete Snapshot</span>
          </button>
        </section>
      )}

      {reports.loaded_snapshot && (
        <div>
          <div className="section-header">
            <h3>
              Snapshot #{reports.loaded_snapshot.id}: {reports.loaded_snapshot.label}
            </h3>
            <span className="section-caption">{reports.loaded_snapshot.created_at}</span>
          </div>
          <DataTable rows={reports.loaded_snapshot.summary} />
        </div>
      )}
    </div>
  );
}
