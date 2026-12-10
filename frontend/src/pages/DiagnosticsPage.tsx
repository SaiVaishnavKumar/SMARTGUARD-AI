import React, { useEffect, useState } from 'react';
import { Play, ShieldAlert, Sparkles } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { DiagnosticEvent, PredictionRecord } from '../types';
import { EmptyState, ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface DiagnosticRunResp {
  diagnostic: DiagnosticEvent;
  prediction: PredictionRecord | null;
  trust_assessment: { overall_trust_status: string; overall_trust_score: number };
  feature_values: Record<string, number>;
  explanations: {
    method: string;
    ranked_features: Array<{ feature: string; contribution: number; abs_contribution: number; feature_value: number }>;
    causation_disclaimer: string;
  };
}

export function DiagnosticsPage() {
  const { selectedEquipmentId, refreshEquipment, refreshHeaderStatus } = useAppContext();
  const [policyMode, setPolicyMode] = useState<'TRUST_GATED_ML' | 'ML_ONLY' | 'THRESHOLD_ONLY'>('TRUST_GATED_ML');
  const [windowSize, setWindowSize] = useState(20);
  const [result, setResult] = useState<DiagnosticRunResp | null>(null);
  const [history, setHistory] = useState<DiagnosticEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = async () => {
    if (!selectedEquipmentId) return;
    const res = await api.get<DiagnosticEvent[]>(`/api/diagnostics/events?equipment_id=${selectedEquipmentId}&limit=15`);
    setHistory(res.data);
  };

  useEffect(() => {
    loadHistory().catch((err) => setError(extractErrorMessage(err)));
  }, [selectedEquipmentId]);

  const handleRun = async () => {
    if (!selectedEquipmentId) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.post<DiagnosticRunResp>('/api/diagnostics/run', {
        equipment_id: selectedEquipmentId,
        policy_mode: policyMode,
        window_size: windowSize,
      });
      setResult(res.data);
      await loadHistory();
      await refreshEquipment();
      await refreshHeaderStatus();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  const shapChart = (result?.explanations?.ranked_features || []).slice(0, 10);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Trust-Gated AI Diagnostics & Explainability</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Distinguishes genuine machine abnormalities, faulty sensors, communication issues, and insufficient evidence.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={policyMode}
            onChange={(e) => setPolicyMode(e.target.value as typeof policyMode)}
            className="bg-[#0e1624] border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-100"
          >
            <option value="TRUST_GATED_ML">Policy: Trust-Gated ML (Recommended)</option>
            <option value="ML_ONLY">Policy: ML-Only (Ungated Baseline)</option>
            <option value="THRESHOLD_ONLY">Policy: Threshold-Only Rules</option>
          </select>
          <input
            type="number"
            min={5}
            max={100}
            value={windowSize}
            onChange={(e) => setWindowSize(Number(e.target.value))}
            className="w-20 bg-[#0e1624] border border-slate-700 rounded-lg px-2.5 py-2 text-xs"
            title="Window size"
          />
          <button
            onClick={handleRun}
            disabled={running || !selectedEquipmentId}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" />
            {running ? 'Running Diagnostics...' : 'Run Diagnostics'}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {result ? (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          <Panel
            title="Decision Engine Verdict"
            subtitle={`Policy: ${result.diagnostic.policy_mode} • Latency: ${result.diagnostic.latency_ms} ms`}
            actions={<StatusBadge value={result.diagnostic.outcome} />}
            className="xl:col-span-1"
          >
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Distinction Category</span>
                  <StatusBadge value={result.diagnostic.distinction_category} />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Sensor Trust Status</span>
                  <StatusBadge value={result.diagnostic.overall_trust_status} />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Model Version</span>
                  <span className="font-mono text-cyan-300">{result.prediction?.model_version || 'N/A'}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Anomaly Score</span>
                  <span className="font-mono text-slate-100">
                    {result.prediction?.anomaly_score !== null && result.prediction?.anomaly_score !== undefined
                      ? `${result.prediction.anomaly_score} (not probability)`
                      : 'Abstained / N/A'}
                  </span>
                </div>
              </div>

              <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                <div className="font-semibold text-slate-200 mb-1">Diagnostic Summary</div>
                <p className="text-slate-300 leading-relaxed">{result.diagnostic.summary}</p>
              </div>

              {result.diagnostic.sensor_fault_reasons.length > 0 && (
                <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-800/50 text-amber-200">
                  <div className="font-semibold flex items-center gap-1.5 mb-1">
                    <ShieldAlert className="w-4 h-4 text-amber-400" />
                    Sensor Fault Reasons
                  </div>
                  <ul className="list-disc pl-4 space-y-0.5">
                    {result.diagnostic.sensor_fault_reasons.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </Panel>

          <Panel
            title="Explainable AI (Feature Contributions)"
            subtitle={`Method: ${result.explanations.method}`}
            actions={<Sparkles className="w-4 h-4 text-cyan-400" />}
            className="xl:col-span-2"
          >
            {shapChart.length === 0 ? (
              <EmptyState
                title="No ML feature contributions for this verdict"
                description="When the decision engine abstains due to unreliable sensors or runs static thresholds, ML attribution is suppressed."
              />
            ) : (
              <>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={shapChart} layout="vertical" margin={{ left: 30, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis type="number" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                      <YAxis type="category" dataKey="feature" tick={{ fontSize: 11, fill: '#cbd5e1' }} width={130} />
                      <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                      <Bar dataKey="contribution" radius={[0, 4, 4, 0]}>
                        {shapChart.map((entry, idx) => (
                          <Cell key={idx} fill={entry.contribution >= 0 ? '#22d3ee' : '#818cf8'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-[11px] text-amber-300/90 mt-3 p-2.5 rounded bg-amber-950/25 border border-amber-900/50">
                  {result.explanations.causation_disclaimer}
                </p>
              </>
            )}
          </Panel>
        </div>
      ) : (
        <EmptyState
          title="Ready to Run Trust-Gated Diagnostics"
          description="Select a decision policy and click Run Diagnostics to evaluate sensor trust, run compatible ML models, and inspect SHAP feature contributions."
        />
      )}

      <Panel title="Diagnostic Event History" subtitle="Persisted decision provenance log">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Policy</th>
                <th className="py-2 pr-3">Outcome</th>
                <th className="py-2 pr-3">Distinction</th>
                <th className="py-2 pr-3">Trust</th>
                <th className="py-2 pr-3">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {history.map((h) => (
                <tr key={h.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{new Date(h.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{h.policy_mode}</td>
                  <td className="py-2 pr-3"><StatusBadge value={h.outcome} /></td>
                  <td className="py-2 pr-3"><StatusBadge value={h.distinction_category} /></td>
                  <td className="py-2 pr-3"><StatusBadge value={h.overall_trust_status} /></td>
                  <td className="py-2 pr-3 text-slate-300 max-w-md truncate">{h.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
