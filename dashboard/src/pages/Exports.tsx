import { useCallback, useEffect, useState } from "react";
import { api, type ExportRecord, type VerifyResult } from "../api";
import { Panel, Pill, formatUtc } from "../components/ui";

const FORMATS = [
  { key: "pdf", label: "PDF case file", hint: "Paper look, for court and for printing" },
  { key: "csv", label: "CSV evidence list", hint: "One row per item, opens in any spreadsheet" },
  { key: "xlsx", label: "XLSX workbook", hint: "Every table, one sheet each" },
];

export default function Exports(props: { caseId: string }) {
  const [records, setRecords] = useState<ExportRecord[]>([]);
  const [checks, setChecks] = useState<Record<string, VerifyResult>>({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setRecords(await api.exports(props.caseId));
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, [props.caseId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function make(fmt: string) {
    setBusy(fmt);
    try {
      await api.createExport(props.caseId, fmt);
      await load();
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function verify(record: ExportRecord) {
    setBusy(record.id);
    try {
      const result = await api.verify(record.id);
      setChecks((current) => ({ ...current, [record.id]: result }));
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="content">
      <div className="rows">
        {error ? (
          <div className="banner red">
            <span>{error}</span>
          </div>
        ) : null}

        <Panel title="Build a case file" hint="One click per format. Every file is sealed with a SHA-256 hash." accent>
          <div className="btn-row">
            {FORMATS.map((format) => (
              <button
                key={format.key}
                className="btn primary"
                disabled={busy !== ""}
                onClick={() => void make(format.key)}
                title={format.hint}
              >
                {busy === format.key ? "Working..." : format.label}
              </button>
            ))}
          </div>
          <p className="hint" style={{ marginBottom: 0 }}>
            The PDF holds the raw messages word for word, then the AI summaries in a separate part. The hash at the
            bottom of the file changes if one byte changes.
          </p>
        </Panel>

        <Panel title="Files built" hint="Check the hash to prove a file did not change" flush>
          {records.length === 0 ? (
            <div className="empty">No files yet. Build one above.</div>
          ) : (
            <div className="scroll-x">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Format</th>
                    <th>File</th>
                    <th>Built (UTC)</th>
                    <th>Size</th>
                    <th>File hash (SHA-256)</th>
                    <th>Check</th>
                  </tr>
                </thead>
                <tbody>
                  {records.map((record) => {
                    const check = checks[record.id];
                    return (
                      <tr key={record.id}>
                        <td className="micro">{record.fmt}</td>
                        <td className="mono">{record.filename}</td>
                        <td className="mono dim">{formatUtc(record.generated_at)}</td>
                        <td className="mono dim">{Math.round(record.byte_size / 1024)} KB</td>
                        <td className="mono dim" style={{ maxWidth: 260, overflowWrap: "anywhere" }}>
                          {record.file_sha256}
                        </td>
                        <td>
                          <div className="btn-row">
                            <button className="btn small" disabled={busy !== ""} onClick={() => void verify(record)}>
                              {busy === record.id ? "..." : "Verify"}
                            </button>
                            {check ? (
                              check.ok ? (
                                <Pill tone="green">Pass</Pill>
                              ) : (
                                <Pill tone="red">Fail</Pill>
                              )
                            ) : null}
                          </div>
                          {check && !check.ok ? (
                            <div className="hint" style={{ marginTop: 4 }}>
                              The file changed after it was built.
                            </div>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel title="Where the files are" hint="On this machine only">
          <p className="hint" style={{ margin: 0 }}>
            Files are written to <span className="mono">data/exports/</span> inside the project. Nothing is uploaded
            to the internet. All content is synthetic demo data.
          </p>
        </Panel>
      </div>
    </div>
  );
}
