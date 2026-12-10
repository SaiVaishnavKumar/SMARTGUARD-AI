import React, { useEffect, useState } from 'react';
import { Download, PlayCircle } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { EvaluationReport } from '../types';
import { EmptyState, ErrorBanner, Panel } from '../components/ui';

export function ReportsEvaluationPage() {
  const { selectedEquipmentId } = useAppContext();
  const [reports, setReports] = useState<EvaluationReport[]>([]);
  const [activeReport, setActiveReport] = useState<EvaluationReport | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = async () => {
    const res = await api.get<EvaluationReport[]>('/api/reports');
    setReports(res.data);
    if (res.data.length > 0 && !activeReport) {
      setActiveReport(res.data[0]);
    }
  };

  useEffect(() => {
    loadReports().catch((err) => setError(extractErrorMessage(err)));
  }, []);

  const handleRunEvaluation = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.post<EvaluationReport>('/api/reports/evaluate', {
        equipment_id: selectedEquipmentId,
        sample_limit: 120,
      });
      setActiveReport(res.data);
      await loadReports();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  const chartData = activeReport
    ? ['threshold_only', 'ml_only', 'trust_gated_ml'].map((key) => {
        const m = activeReport.comparison_metrics[key] || {};
        return {
          policy: key.replace(/_/g, ' ').toUpperCase(),
          accuracy: Number(m.accuracy || 0),
          precision: Number(m.precision || 0),
          recall: Number(m.recall || 0),
          f1_score: Number(m.f1_score || 0),
          sensor_fault_fa: Number(m.false_alarm_rate_on_sensor_faults || 0),
        };
      })
    : [];

  const apiBase = import.meta.env.VITE_API_BASE_URL || '';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Reports & Comparative Evaluation</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            All metrics are calculated strictly from actual persisted telemetry windows, fault injection experiments, and RAG logs.
          </p>
        </div>
        <button
          onClick={handleRunEvaluation}
          disabled={running}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
        >
          <PlayCircle className="w-4 h-4" />
          {running ? 'Evaluating...' : 'Run Comparative Evaluation'}
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {!activeReport ? (
        <EmptyState
          title="No evaluation runs saved yet"
          description="Click Run Comparative Evaluation to benchmark Threshold-Only, ML-Only, and Trust-Gated ML on stored data."
        />
      ) : (
        <>
          <Panel
            title={`Evaluation Summary — ${activeReport.dataset_name}`}
            subtitle={`Evaluated ${activeReport.sample_count} stored samples • ${new Date(activeReport.created_at).toLocaleString()}`}
            actions={
              <div className="flex gap-2">
                <a
                  href={`${apiBase}/api/reports/${activeReport.id}/export/csv`}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200"
                >
                  <Download className="w-3.5 h-3.5" /> CSV
                </a>
                <a
                  href={`${apiBase}/api/reports/${activeReport.id}/export/pdf`}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200"
                >
                  <Download className="w-3.5 h-3.5" /> PDF
                </a>
              </div>
            }
          >
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="policy" tick={{ fontSize: 10, fill: '#cbd5e1' }} />
                    <YAxis domain={[0, 1]} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="accuracy" name="Accuracy" fill="#38bdf8" />
                    <Bar dataKey="f1_score" name="F1-Score" fill="#34d399" />
                    <Bar dataKey="sensor_fault_fa" name="Sensor-Fault False Alarm Rate" fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Monitoring Policy</th>
                      <th className="py-2 pr-3">Accuracy</th>
                      <th className="py-2 pr-3">Precision</th>
                      <th className="py-2 pr-3">Recall</th>
                      <th className="py-2 pr-3">F1</th>
                      <th className="py-2 pr-3">Flagged %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {chartData.map((row) => (
                      <tr key={row.policy}>
                        <td className="py-2.5 pr-3 font-semibold text-cyan-300">{row.policy}</td>
                        <td className="py-2.5 pr-3 tabular-nums">{row.accuracy}</td>
                        <td className="py-2.5 pr-3 tabular-nums">{row.precision}</td>
                        <td className="py-2.5 pr-3 tabular-nums">{row.recall}</td>
                        <td className="py-2.5 pr-3 tabular-nums">{row.f1_score}</td>
                        <td className="py-2.5 pr-3 tabular-nums">
                          {String(
                            activeReport.comparison_metrics[row.policy.toLowerCase().replace(/ /g, '_')]?.percentage_flagged ?? '—'
                          )}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-4 text-xs">
                  <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                    <div className="text-slate-400">Sensor Fault Detection</div>
                    <div className="font-bold text-slate-100 mt-1">
                      F1: {String(activeReport.sensor_fault_metrics.f1_score ?? 'N/A')} ({String(activeReport.sensor_fault_metrics.experiment_count ?? 0)} runs)
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                    <div className="text-slate-400">System Performance</div>
                    <div className="font-bold text-slate-100 mt-1">
                      {String(activeReport.system_metrics.avg_diagnostic_latency_ms ?? '—')} ms • {String(activeReport.system_metrics.data_completeness_pct ?? '—')}% complete
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                    <div className="text-slate-400">RAG Grounding</div>
                    <div className="font-bold text-slate-100 mt-1">
                      Citations: {activeReport.rag_metrics.citation_coverage !== null ? `${Number(activeReport.rag_metrics.citation_coverage) * 100}%` : 'No queries'}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </Panel>

          <Panel title="Saved Evaluation History">
            <div className="space-y-2 text-xs">
              {reports.map((r) => (
                <button
                  type="button"
                  key={r.id}
                  onClick={() => setActiveReport(r)}
                  className={`w-full text-left p-3 rounded-lg border cursor-pointer flex items-center justify-between gap-3 ${
                    activeReport.id === r.id ? 'bg-[#121d31] border-cyan-500/50' : 'bg-[#0a111d] border-slate-800'
                  }`}
                >
                  <span className="font-medium text-slate-200">{r.dataset_name}</span>
                  <span className="text-slate-400">{new Date(r.created_at).toLocaleString()}</span>
                </button>
              ))}
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}
