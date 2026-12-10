import React, { useEffect, useState } from 'react';
import { CheckCircle2, Layers, Play } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { ModelRegistryEntry } from '../types';
import { ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface TrainingRun {
  id: number;
  model_id: number | null;
  model_type: string;
  split_strategy: string;
  train_count: number;
  val_count: number;
  test_count: number;
  duration_ms: number;
  status: string;
  created_at: string;
}

export function ModelRegistryPage() {
  const { selectedEquipmentId } = useAppContext();
  const [models, setModels] = useState<ModelRegistryEntry[]>([]);
  const [runs, setRuns] = useState<TrainingRun[]>([]);
  const [modelType, setModelType] = useState<'ISOLATION_FOREST' | 'RANDOM_FOREST' | 'XGBOOST'>('ISOLATION_FOREST');
  const [contamination, setContamination] = useState(0.1);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = async () => {
    const [mRes, rRes] = await Promise.all([
      api.get<ModelRegistryEntry[]>('/api/models'),
      api.get<TrainingRun[]>('/api/ml/training-runs'),
    ]);
    setModels(mRes.data);
    setRuns(rRes.data);
  };

  useEffect(() => {
    loadAll().catch((err) => setError(extractErrorMessage(err)));
  }, []);

  const handleTrain = async () => {
    setTraining(true);
    setError(null);
    setMsg(null);
    try {
      const res = await api.post('/api/ml/train', {
        equipment_id: modelType === 'ISOLATION_FOREST' ? selectedEquipmentId : null,
        model_type: modelType,
        contamination,
        split_strategy: 'CHRONOLOGICAL',
      });
      setMsg(`Trained ${res.data.model.model_name} (${res.data.model.version}) without data leakage.`);
      await loadAll();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setTraining(false);
    }
  };

  const handleActivate = async (id: number) => {
    setError(null);
    setMsg(null);
    try {
      await api.post(`/api/models/${id}/activate`);
      await loadAll();
      setMsg('Model activated for compatible diagnostics.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">ML Model Registry & Training Pipeline</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Chronological/group-preserving splits with train-only scaler fitting and versioned joblib persistence.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select value={modelType} onChange={(e) => setModelType(e.target.value as typeof modelType)} className="bg-[#0e1624] border border-slate-700 rounded-lg px-3 py-2">
            <option value="ISOLATION_FOREST">Isolation Forest (Unsupervised Baseline)</option>
            <option value="RANDOM_FOREST">Random Forest (Labelled Classifier)</option>
            <option value="XGBOOST">XGBoost (Optional Comparison)</option>
          </select>
          {modelType === 'ISOLATION_FOREST' && (
            <input type="number" step="0.02" min="0.02" max="0.4" value={contamination} onChange={(e) => setContamination(Number(e.target.value))} className="w-20 bg-[#0e1624] border border-slate-700 rounded-lg px-2.5 py-2" title="Contamination" />
          )}
          <button
            onClick={handleTrain}
            disabled={training}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" />
            {training ? 'Training...' : 'Train New Model'}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}
      {msg && (
        <div className="px-4 py-2.5 rounded-lg bg-emerald-950/50 border border-emerald-700/60 text-emerald-200 text-xs">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {models.map((m) => (
          <Panel
            key={m.id}
            title={`${m.model_name} (${m.version})`}
            subtitle={`Schema: ${m.feature_schema} • Dataset: ${m.training_dataset}`}
            actions={
              m.is_active ? (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-950/70 border border-emerald-700/60 text-emerald-300 text-[11px] font-medium">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Active
                </span>
              ) : (
                <button
                  onClick={() => handleActivate(m.id)}
                  className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs text-cyan-300 cursor-pointer"
                >
                  Activate
                </button>
              )
            }
          >
            <div className="space-y-2.5 text-xs">
              <div className="flex flex-wrap gap-1.5">
                {m.feature_columns.map((fc) => (
                  <span key={fc} className="px-2 py-0.5 rounded bg-[#0a111d] border border-slate-800 font-mono text-[11px] text-slate-300">
                    {fc}
                  </span>
                ))}
              </div>
              <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800 grid grid-cols-2 gap-2">
                {Object.entries(m.metrics).slice(0, 6).map(([k, v]) => (
                  <div key={k}>
                    <span className="text-slate-400">{k}: </span>
                    <span className="font-mono text-slate-100">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</span>
                  </div>
                ))}
              </div>
              {m.notes && <p className="text-[11px] text-slate-400">{m.notes}</p>}
            </div>
          </Panel>
        ))}
      </div>

      <Panel title="Training Run History" actions={<Layers className="w-4 h-4 text-cyan-400" />}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Time</th>
                <th className="py-2 pr-3">Model Type</th>
                <th className="py-2 pr-3">Split Strategy</th>
                <th className="py-2 pr-3">Train / Val / Test</th>
                <th className="py-2 pr-3">Duration</th>
                <th className="py-2 pr-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {runs.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{new Date(r.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{r.model_type}</td>
                  <td className="py-2 pr-3">{r.split_strategy}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.train_count} / {r.val_count} / {r.test_count}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.duration_ms} ms</td>
                  <td className="py-2 pr-3"><StatusBadge value={r.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
