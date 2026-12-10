import React, { useEffect, useState } from 'react';
import { FlaskConical, RotateCcw, Zap } from 'lucide-react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { FaultInjectionExperiment } from '../types';
import { EmptyState, ErrorBanner, Panel, StatusBadge } from '../components/ui';

export function FaultInjectionPage() {
  const { selectedEquipmentId, refreshEquipment } = useAppContext();
  const [sensorChannel, setSensorChannel] = useState('vibration');
  const [faultType, setFaultType] = useState<'DROPOUT' | 'FLATLINE' | 'DRIFT' | 'BIAS' | 'NOISE' | 'SPIKE'>('DROPOUT');
  const [intensity, setIntensity] = useState(1.5);
  const [durationSeconds, setDurationSeconds] = useState(30);
  const [recordCount, setRecordCount] = useState(24);
  const [latestExp, setLatestExp] = useState<FaultInjectionExperiment | null>(null);
  const [experiments, setExperiments] = useState<FaultInjectionExperiment[]>([]);
  const [running, setRunning] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadExperiments = async () => {
    if (!selectedEquipmentId) return;
    const res = await api.get<FaultInjectionExperiment[]>(`/api/fault-injection/experiments?equipment_id=${selectedEquipmentId}&limit=15`);
    setExperiments(res.data);
    if (!latestExp && res.data.length > 0) setLatestExp(res.data[0]);
  };

  useEffect(() => {
    loadExperiments().catch((err) => setError(extractErrorMessage(err)));
  }, [selectedEquipmentId]);

  const handleInject = async () => {
    if (!selectedEquipmentId) return;
    setRunning(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.post<FaultInjectionExperiment>('/api/fault-injection/inject', {
        equipment_id: selectedEquipmentId,
        sensor_channel: sensorChannel,
        fault_type: faultType,
        intensity,
        duration_seconds: durationSeconds,
        record_count: recordCount,
        persist_to_measurements: true,
      });
      setLatestExp(res.data);
      setStatusMsg(`Software-injected fault (${faultType} on ${sensorChannel}) completed: ${res.data.detection_result}`);
      await loadExperiments();
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  const handleReset = async () => {
    if (!selectedEquipmentId) return;
    setError(null);
    setStatusMsg(null);
    setRunning(true);
    try {
      const res = await api.post(`/api/fault-injection/reset/${selectedEquipmentId}`);
      setStatusMsg(res.data.message);
      setLatestExp(null);
      await refreshEquipment();
      await loadExperiments();
      setLatestExp(null);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  const comparisonSeries = latestExp
    ? latestExp.original_signal.map((orig, idx) => ({
        sample: idx + 1,
        original: orig,
        modified: latestExp.modified_signal[idx],
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Fault Injection Laboratory</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Inject controlled software sensor faults to verify Trust Engine detection and Trust-Gated abstention.
          </p>
        </div>
        <button
          onClick={handleReset}
          disabled={running || !selectedEquipmentId}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 disabled:opacity-60 cursor-pointer"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          Reset to Clean Data
        </button>
      </div>

      {error && <ErrorBanner message={error} />}
      {statusMsg && (
        <div className="px-4 py-2.5 rounded-lg bg-amber-950/40 border border-amber-700/60 text-amber-200 text-xs">
          {statusMsg} — <span className="font-semibold">Labelled SOFTWARE_INJECTED_FAULT (not a physical motor failure).</span>
        </div>
      )}

      <Panel title="Configure Software Fault Injection" subtitle="Select channel, fault mode, intensity, and window size">
        <div className="grid grid-cols-2 md:grid-cols-6 gap-3 items-end text-xs">
          <div>
            <label className="text-slate-400 block mb-1">Sensor Channel</label>
            <select value={sensorChannel} onChange={(e) => setSensorChannel(e.target.value)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-2.5 py-2">
              <option value="vibration">vibration (g)</option>
              <option value="temperature">temperature (°C)</option>
              <option value="rpm">rpm</option>
              <option value="current">current (A)</option>
            </select>
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Fault Type</label>
            <select value={faultType} onChange={(e) => setFaultType(e.target.value as typeof faultType)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-2.5 py-2">
              <option value="DROPOUT">Dropout (Missing)</option>
              <option value="FLATLINE">Flatline (Stuck)</option>
              <option value="DRIFT">Gradual Drift</option>
              <option value="BIAS">Fixed Bias</option>
              <option value="NOISE">Random Noise</option>
              <option value="SPIKE">Isolated Spike</option>
            </select>
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Intensity</label>
            <input type="number" step="0.2" min="0.2" max="10" value={intensity} onChange={(e) => setIntensity(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-2.5 py-2" />
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Duration (s)</label>
            <input type="number" min="10" max="600" value={durationSeconds} onChange={(e) => setDurationSeconds(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-2.5 py-2" />
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Record Count</label>
            <input type="number" min="10" max="100" value={recordCount} onChange={(e) => setRecordCount(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-2.5 py-2" />
          </div>
          <button
            onClick={handleInject}
            disabled={running || !selectedEquipmentId}
            className="inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold cursor-pointer"
          >
            <Zap className="w-3.5 h-3.5" />
            {running ? 'Processing...' : 'Start Injection'}
          </button>
        </div>
      </Panel>

      {latestExp ? (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          <Panel title="Experiment Result" subtitle={latestExp.label_note} actions={<FlaskConical className="w-4 h-4 text-amber-400" />}>
            <div className="space-y-2.5 text-xs">
              <div className="flex justify-between p-2.5 rounded bg-[#0a111d] border border-slate-800">
                <span className="text-slate-400">Injected Fault</span>
                <span className="font-mono text-amber-300">{latestExp.fault_type} on {latestExp.sensor_channel}</span>
              </div>
              <div className="flex justify-between p-2.5 rounded bg-[#0a111d] border border-slate-800">
                <span className="text-slate-400">Trust Before → After</span>
                <span className="font-bold tabular-nums">
                  <span className="text-emerald-400">{latestExp.trust_before}</span> →{' '}
                  <span className="text-rose-400">{latestExp.trust_after}</span>
                </span>
              </div>
              <div className="flex justify-between p-2.5 rounded bg-[#0a111d] border border-slate-800">
                <span className="text-slate-400">Detection Accuracy</span>
                <span className="font-bold text-cyan-300">{latestExp.detection_accuracy ?? 'N/A'}%</span>
              </div>
              <div className="p-2.5 rounded bg-[#0a111d] border border-slate-800">
                <div className="text-slate-400 mb-1">Detection Outcome</div>
                <div className="text-slate-100 font-medium">{latestExp.detection_result}</div>
              </div>
            </div>
          </Panel>

          <Panel title="Original vs Modified Signal Comparison" subtitle="Null breaks indicate dropped packets / sensor dropout" className="xl:col-span-2">
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={comparisonSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="sample" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} domain={['auto', 'auto']} />
                  <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="original" name="Original Clean Signal" stroke="#34d399" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="modified" name="Software-Injected Signal" stroke="#f59e0b" dot={{ r: 2 }} strokeWidth={2} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Panel>
        </div>
      ) : (
        <EmptyState title="No fault experiments yet" description="Configure a fault injection above and click Start Injection." />
      )}

      <Panel title="Saved Fault Injection Experiments">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Time</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3">Fault</th>
                <th className="py-2 pr-3">Trust Before → After</th>
                <th className="py-2 pr-3">Accuracy</th>
                <th className="py-2 pr-3">Detection Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {experiments.map((ex) => (
                <tr key={ex.id} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">
                    <button
                      type="button"
                      onClick={() => setLatestExp(ex)}
                      className="text-left hover:text-cyan-300 focus-visible:outline focus-visible:outline-cyan-400"
                      aria-label={`View ${ex.fault_type} experiment on ${ex.sensor_channel}`}
                    >
                      {new Date(ex.created_at).toLocaleString()}
                    </button>
                  </td>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{ex.sensor_channel}</td>
                  <td className="py-2 pr-3"><StatusBadge value={ex.fault_type} /></td>
                  <td className="py-2 pr-3 tabular-nums">{ex.trust_before} → {ex.trust_after}</td>
                  <td className="py-2 pr-3 tabular-nums">{ex.detection_accuracy}%</td>
                  <td className="py-2 pr-3 text-slate-200">{ex.detection_result}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
