import React, { useEffect, useState } from 'react';
import { Database, FileSpreadsheet, Upload } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { DatasetItem } from '../types';
import { ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface PreviewResp {
  filename: string;
  detected_columns: string[];
  suggested_mapping: Record<string, string | null>;
  preview_rows: Array<Record<string, unknown>>;
  total_rows: number;
}

interface ImportResult {
  dataset: DatasetItem;
  accepted_count: number;
  rejected_count: number;
  accepted_preview: Array<Record<string, unknown>>;
  rejected_rows: Array<{ row_number: number; raw_row: Record<string, unknown>; reasons: string[] }>;
}

export function DatasetStudioPage() {
  const { selectedEquipmentId, refreshEquipment } = useAppContext();
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewResp | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [tempUnit, setTempUnit] = useState('C');
  const [importResult, setImportResult] = useState<ImportResult | null>(null);
  const [publicKind, setPublicKind] = useState<'AI4I_2020' | 'CWRU_BEARING' | 'PADERBORN_BEARING'>('AI4I_2020');
  const [rowLimit, setRowLimit] = useState(100);
  const [loading, setLoading] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDatasets = async () => {
    const res = await api.get<DatasetItem[]>('/api/datasets');
    setDatasets(res.data);
  };

  useEffect(() => {
    loadDatasets().catch((err) => setError(extractErrorMessage(err)));
  }, []);

  const handlePreview = async (selectedFile: File) => {
    setFile(selectedFile);
    setPreview(null);
    setImportResult(null);
    setError(null);
    setNotice(null);
    setPreviewing(true);
    const fd = new FormData();
    fd.append('file', selectedFile);
    try {
      const res = await api.post<PreviewResp>('/api/datasets/preview-csv', fd);
      setPreview(res.data);
      const nextMap: Record<string, string> = {};
      for (const [k, v] of Object.entries(res.data.suggested_mapping)) {
        if (v) nextMap[k] = v;
      }
      setMapping(nextMap);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setPreviewing(false);
    }
  };

  const handleImportCsv = async () => {
    if (!file || !selectedEquipmentId) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    const fd = new FormData();
    fd.append('file', file);
    fd.append('equipment_id', String(selectedEquipmentId));
    fd.append('column_mapping_json', JSON.stringify(mapping));
    fd.append('unit_overrides_json', JSON.stringify({ temperature: tempUnit }));
    try {
      const res = await api.post<ImportResult>('/api/datasets/import-csv', fd);
      setImportResult(res.data);
      await loadDatasets();
      await refreshEquipment();
      setNotice(`CSV import finished: ${res.data.accepted_count} accepted, ${res.data.rejected_count} rejected.`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handlePublicImport = async () => {
    if (!selectedEquipmentId) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.post<DatasetItem>('/api/datasets/import-public', {
        dataset_kind: publicKind,
        equipment_id: selectedEquipmentId,
        row_limit: rowLimit,
      });
      await loadDatasets();
      await refreshEquipment();
      setNotice(`Imported ${res.data.accepted_rows} rows from ${res.data.name}.`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Dataset Studio & Public Benchmark Adapters</h1>
        <p className="text-xs text-slate-400 mt-0.5">
          Upload CSV files with column mapping and accepted/rejected row validation, or load benchmark datasets with strict field fidelity.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && (
        <div role="status" className="px-4 py-2.5 rounded-lg bg-emerald-950/50 border border-emerald-700/60 text-emerald-200 text-xs">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Panel title="CSV Upload, Column Mapping & Validation" subtitle="Original CSV file is preserved untouched on import">
          <div className="space-y-4 text-xs">
            <label className="flex flex-col items-center justify-center p-6 border-2 border-dashed border-slate-700 rounded-xl bg-[#0a111d] hover:border-cyan-500/60 cursor-pointer">
              <Upload className="w-6 h-6 text-cyan-400 mb-2" />
              <span className="font-medium text-slate-200">{file ? file.name : 'Choose a CSV telemetry file'}</span>
              <span className="text-[11px] text-slate-500 mt-1">Columns are previewed and validated before import</span>
              <input
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handlePreview(f);
                }}
              />
            </label>

            {previewing && <p className="text-xs text-cyan-300">Uploading and previewing CSV rows...</p>}

            {preview && (
              <div className="space-y-3 p-3.5 rounded-xl bg-[#0a111d] border border-slate-800">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-200">Column Mapping ({preview.total_rows} rows)</span>
                  <select value={tempUnit} onChange={(e) => setTempUnit(e.target.value)} className="bg-[#080d16] border border-slate-700 rounded px-2 py-1">
                    <option value="C">Temp Unit: °C</option>
                    <option value="K">Temp Unit: K (Convert to °C)</option>
                    <option value="F">Temp Unit: °F (Convert to °C)</option>
                  </select>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
                  {['temperature', 'vibration', 'rpm', 'current', 'timestamp', 'label'].map((canonical) => (
                    <div key={canonical}>
                      <label className="text-[11px] text-slate-400 block mb-1">{canonical}</label>
                      <select
                        value={mapping[canonical] || ''}
                        onChange={(e) => setMapping({ ...mapping, [canonical]: e.target.value })}
                        className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5"
                      >
                        <option value="">-- Unmapped --</option>
                        {preview.detected_columns.map((col) => (
                          <option key={col} value={col}>{col}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
                <div>
                  <div className="mb-1 text-[11px] font-medium text-slate-300">CSV preview (first {preview.preview_rows.length} rows)</div>
                  <div className="overflow-x-auto rounded-lg border border-slate-800">
                    <table className="w-full min-w-max text-left text-[11px]">
                      <thead className="bg-[#080d16] text-slate-400">
                        <tr>
                          {preview.detected_columns.map((column) => (
                            <th key={column} className="px-2 py-1.5 font-medium">{column}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {preview.preview_rows.map((row, index) => (
                          <tr key={index}>
                            {preview.detected_columns.map((column) => (
                              <td key={column} className="max-w-48 truncate px-2 py-1.5 text-slate-300">
                                {String(row[column] ?? '')}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <button
                  onClick={handleImportCsv}
                  disabled={loading}
                  className="w-full py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold cursor-pointer"
                >
                  {loading ? 'Validating & Importing...' : 'Validate & Import Accepted Rows'}
                </button>
              </div>
            )}

            {importResult && (
              <div className="p-3.5 rounded-xl bg-[#0a111d] border border-slate-800 space-y-2">
                <div className="flex items-center justify-between font-semibold">
                  <span className="text-emerald-300">Accepted: {importResult.accepted_count}</span>
                  <span className="text-rose-300">Rejected: {importResult.rejected_count}</span>
                </div>
                {importResult.rejected_rows.length > 0 && (
                  <div className="max-h-40 overflow-y-auto space-y-1 text-[11px]">
                    {importResult.rejected_rows.map((r) => (
                      <div key={r.row_number} className="p-2 rounded bg-rose-950/30 border border-rose-900/50 text-rose-200">
                        Row #{r.row_number}: {r.reasons.join('; ')}
                      </div>
                    ))}
                  </div>
                )}
                {importResult.accepted_preview.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-medium text-slate-300">Accepted record preview</div>
                    <div className="overflow-x-auto rounded-lg border border-slate-800">
                      <table className="w-full min-w-max text-left text-[11px]">
                        <thead className="bg-[#080d16] text-slate-400">
                          <tr>
                            {Object.keys(importResult.accepted_preview[0]).map((column) => (
                              <th key={column} className="px-2 py-1.5 font-medium">{column}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/70">
                          {importResult.accepted_preview.map((row, index) => (
                            <tr key={index}>
                              {Object.keys(importResult.accepted_preview[0]).map((column) => (
                                <td key={column} className="px-2 py-1.5 text-slate-300">{String(row[column] ?? '')}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </Panel>

        <Panel title="Public Benchmark Dataset Adapter" subtitle="Strict channel fidelity — unsupported sensors remain NULL">
          <div className="space-y-3 text-xs">
            <div>
              <label className="text-slate-400 block mb-1">Benchmark Dataset</label>
              <select value={publicKind} onChange={(e) => setPublicKind(e.target.value as typeof publicKind)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2">
                <option value="AI4I_2020">UCI AI4I 2020 Predictive Maintenance (Tabular: Temp, RPM, Torque, Tool Wear)</option>
                <option value="CWRU_BEARING">CWRU Bearing Benchmark (Vibration + Shaft RPM)</option>
                <option value="PADERBORN_BEARING">Paderborn Bearing Benchmark (Vibration + Current + RPM)</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Sample Rows to Load</label>
              <input type="number" min={20} max={500} value={rowLimit} onChange={(e) => setRowLimit(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
            </div>
            <div className="p-3 rounded-lg bg-amber-950/25 border border-amber-900/50 text-amber-200 text-[11px]">
              Fidelity Guarantee: UCI AI4I 2020 contains tabular thermal/speed/torque variables and does NOT contain vibration waveforms. SMARTGUARD AI leaves vibration strictly NULL rather than fabricating synthetic vibrations.
            </div>
            <button
              onClick={handlePublicImport}
              disabled={loading || !selectedEquipmentId}
              className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-cyan-300 font-semibold cursor-pointer"
            >
              <Database className="w-4 h-4" />
              Import Benchmark Adapter Sample
            </button>
          </div>
        </Panel>
      </div>

      <Panel title="Stored Datasets" subtitle="All uploaded and benchmark datasets registered in PostgreSQL/SQLite">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Provenance</th>
                <th className="py-2 pr-3">Accepted / Total</th>
                <th className="py-2 pr-3">Rejected</th>
                <th className="py-2 pr-3">Available Channels</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {datasets.map((d) => (
                <tr key={d.id}>
                  <td className="py-2 pr-3 font-medium text-slate-100 flex items-center gap-1.5">
                    <FileSpreadsheet className="w-3.5 h-3.5 text-cyan-400" />
                    {d.name}
                  </td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{d.dataset_type}</td>
                  <td className="py-2 pr-3"><StatusBadge value={d.source_provenance} /></td>
                  <td className="py-2 pr-3 tabular-nums">{d.accepted_rows} / {d.total_rows}</td>
                  <td className="py-2 pr-3 tabular-nums text-rose-300">{d.rejected_rows}</td>
                  <td className="py-2 pr-3 font-mono text-[11px] text-cyan-300">{d.available_channels.join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
