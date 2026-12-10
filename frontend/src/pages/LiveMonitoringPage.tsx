import React, { useEffect, useState } from 'react';
import { Activity, PlusCircle, RefreshCw } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { Measurement } from '../types';
import { EmptyState, ErrorBanner, LoadingState, Panel, StatusBadge } from '../components/ui';

export function LiveMonitoringPage() {
  const { equipmentList, selectedEquipmentId, refreshHeaderStatus } = useAppContext();
  const [measurements, setMeasurements] = useState<Measurement[]>([]);
  const [sourceFilter, setSourceFilter] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitMsg, setSubmitMsg] = useState<string | null>(null);

  // Manual sensor input form
  const [temperature, setTemperature] = useState('44.5');
  const [vibration, setVibration] = useState('0.18');
  const [rpm, setRpm] = useState('1455');
  const [current, setCurrent] = useState('1.92');
  const [dataSource, setDataSource] = useState('MANUAL');
  const [submitting, setSubmitting] = useState(false);

  const selectedEq = equipmentList.find((e) => e.id === selectedEquipmentId) || equipmentList[0];

  const loadMeasurements = async () => {
    if (!selectedEq) return;
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({ equipment_id: String(selectedEq.id), limit: '60' });
      if (sourceFilter) qs.set('data_source', sourceFilter);
      const res = await api.get<Measurement[]>(`/api/measurements?${qs.toString()}`);
      setMeasurements(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMeasurements();
  }, [selectedEq?.id, sourceFilter]);

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEq) return;
    setSubmitting(true);
    setError(null);
    setSubmitMsg(null);
    try {
      const res = await api.post('/api/measurements/manual', {
        equipment_id: selectedEq.id,
        temperature: temperature === '' ? null : Number(temperature),
        vibration: vibration === '' ? null : Number(vibration),
        rpm: rpm === '' ? null : Number(rpm),
        current: current === '' ? null : Number(current),
        data_source: dataSource,
        run_assessment: true,
      });
      const trustStatus = res.data?.trust_assessment?.overall_trust_status || 'ASSESSED';
      setSubmitMsg(`Reading stored in database (Source: ${dataSource}). Sensor Trust Status: ${trustStatus}.`);
      await loadMeasurements();
      await refreshHeaderStatus();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const chartData = [...measurements].reverse().map((m) => ({
    time: new Date(m.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    temperature: m.temperature,
    vibration: m.vibration,
    rpm: m.rpm,
    current: m.current,
  }));

  const latest = measurements[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Live Monitoring & Manual Telemetry Input</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Inspect multi-channel waveforms and submit validated manual sensor readings with full source provenance.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="bg-[#0e1624] border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs"
          >
            <option value="">All Data Sources</option>
            <option value="DEMO">DEMO</option>
            <option value="MANUAL">MANUAL</option>
            <option value="REPLAY">REPLAY</option>
            <option value="UPLOADED_DATASET">UPLOADED_DATASET</option>
            <option value="PUBLIC_DATASET">PUBLIC_DATASET</option>
            <option value="FAULT_INJECTED">FAULT_INJECTED</option>
            <option value="DEVICE_ESP32">DEVICE_ESP32 (Phase II)</option>
          </select>
          <button
            onClick={loadMeasurements}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadMeasurements} />}
      {submitMsg && (
        <div className="px-4 py-2.5 rounded-lg bg-emerald-950/50 border border-emerald-700/60 text-emerald-200 text-xs">
          {submitMsg}
        </div>
      )}

      {/* Latest channel cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: 'Temperature', val: latest?.temperature, unit: '°C' },
          { label: 'Vibration', val: latest?.vibration, unit: 'g' },
          { label: 'Shaft Speed', val: latest?.rpm, unit: 'RPM' },
          { label: 'Motor Current', val: latest?.current, unit: 'A' },
        ].map((c) => (
          <div key={c.label} className="bg-[#0e1624] border border-slate-800 rounded-xl p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>{c.label}</span>
              <Activity className="w-3.5 h-3.5 text-cyan-400" />
            </div>
            <div className="text-2xl font-bold mt-2 tabular-nums text-slate-100">
              {c.val !== null && c.val !== undefined ? `${c.val} ${c.unit}` : 'NULL'}
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              Source: {latest?.data_source || 'N/A'}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Manual Input Form */}
        <Panel title="Manual Sensor Input" subtitle={`Target asset: ${selectedEq?.equipment_code || 'None'}`}>
          <form onSubmit={handleManualSubmit} className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-slate-400 block mb-1">Temperature (°C)</label>
                <input type="number" step="0.01" value={temperature} onChange={(e) => setTemperature(e.target.value)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
              </div>
              <div>
                <label className="text-slate-400 block mb-1">Vibration (g)</label>
                <input type="number" step="0.001" value={vibration} onChange={(e) => setVibration(e.target.value)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
              </div>
              <div>
                <label className="text-slate-400 block mb-1">RPM</label>
                <input type="number" step="1" min="0" value={rpm} onChange={(e) => setRpm(e.target.value)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
              </div>
              <div>
                <label className="text-slate-400 block mb-1">Current (A)</label>
                <input type="number" step="0.01" value={current} onChange={(e) => setCurrent(e.target.value)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
              </div>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Data Source Provenance</label>
              <select value={dataSource} onChange={(e) => setDataSource(e.target.value)} className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2">
                <option value="MANUAL">MANUAL</option>
                <option value="DEMO">DEMO</option>
                <option value="SYNTHETIC">SYNTHETIC</option>
              </select>
            </div>
            <button
              type="submit"
              disabled={submitting || !selectedEq}
              className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold cursor-pointer"
            >
              <PlusCircle className="w-4 h-4" />
              {submitting ? 'Validating & Saving...' : 'Submit Reading & Assess Trust'}
            </button>
          </form>
        </Panel>

        {/* Multi-channel chart */}
        <Panel title="Channel Waveform History" subtitle="Last 60 persisted records" className="xl:col-span-2">
          {loading ? (
            <LoadingState />
          ) : chartData.length === 0 ? (
            <EmptyState title="No readings match filter" description="Submit a manual reading or clear the source filter." />
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={24} />
                  <YAxis yAxisId="left" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                  <Line yAxisId="left" type="monotone" dataKey="temperature" name="Temp (°C)" stroke="#38bdf8" dot={false} strokeWidth={2} />
                  <Line yAxisId="left" type="monotone" dataKey="current" name="Current (A)" stroke="#34d399" dot={false} strokeWidth={2} />
                  <Line yAxisId="right" type="monotone" dataKey="rpm" name="RPM" stroke="#a78bfa" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
      </div>

      {/* Stored Measurements Table */}
      <Panel title="Stored Telemetry Ledger" subtitle="Preserves original acquisition timestamps and provenance tags">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Recorded At</th>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">Temp (°C)</th>
                <th className="py-2 pr-3">Vib (g)</th>
                <th className="py-2 pr-3">RPM</th>
                <th className="py-2 pr-3">Current (A)</th>
                <th className="py-2 pr-3">Label / Scenario</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {measurements.slice(0, 25).map((m) => (
                <tr key={m.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-300">{new Date(m.recorded_at).toLocaleString()}</td>
                  <td className="py-2 pr-3"><StatusBadge value={m.data_source} /></td>
                  <td className="py-2 pr-3 tabular-nums">{m.temperature ?? 'NULL'}</td>
                  <td className="py-2 pr-3 tabular-nums">{m.vibration ?? 'NULL'}</td>
                  <td className="py-2 pr-3 tabular-nums">{m.rpm ?? 'NULL'}</td>
                  <td className="py-2 pr-3 tabular-nums">{m.current ?? 'NULL'}</td>
                  <td className="py-2 pr-3 text-slate-400">{m.label || m.scenario_name || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
