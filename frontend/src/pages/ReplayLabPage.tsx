import React, { useEffect, useRef, useState } from 'react';
import { Pause, Play, RotateCcw, Square } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { Measurement } from '../types';
import { ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface ScenarioOption {
  id: string;
  label: string;
}

export function ReplayLabPage() {
  const { selectedEquipmentId, refreshEquipment } = useAppContext();
  const [scenarios, setScenarios] = useState<ScenarioOption[]>([]);
  const [selectedScenario, setSelectedScenario] = useState('normal');
  const [speed, setSpeed] = useState(1.0);
  const [status, setStatus] = useState('STOPPED');
  const [stepCount, setStepCount] = useState(0);
  const [stream, setStream] = useState<Measurement[]>([]);
  const [trustStatus, setTrustStatus] = useState<string>('ACCEPTABLE');
  const [controlBusy, setControlBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    api.get('/api/replay/scenarios')
      .then((r) => setScenarios(r.data.scenarios || []))
      .catch((err) => setError(extractErrorMessage(err)));
  }, []);

  useEffect(() => {
    if (!selectedEquipmentId) return;
    api.get(`/api/replay/status/${selectedEquipmentId}`).then((r) => {
      setStatus(r.data.status || 'STOPPED');
      setStepCount(r.data.step || 0);
      setSpeed(r.data.speed_multiplier || 1.0);
    }).catch((err) => setError(extractErrorMessage(err)));
    api.get<Measurement[]>(`/api/measurements?equipment_id=${selectedEquipmentId}&data_source=REPLAY&limit=35`)
      .then((r) => setStream([...r.data].reverse()))
      .catch((err) => setError(extractErrorMessage(err)));
  }, [selectedEquipmentId]);

  useEffect(() => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (status === 'RUNNING' && selectedEquipmentId) {
      const intervalMs = Math.max(400, Math.round(1600 / speed));
      timerRef.current = window.setInterval(async () => {
        try {
          const res = await api.post(`/api/replay/step/${selectedEquipmentId}?batch_size=1`);
          setStepCount(res.data.state?.step || 0);
          if (res.data.trust_assessment?.overall_trust_status) {
            setTrustStatus(res.data.trust_assessment.overall_trust_status);
          }
          if (Array.isArray(res.data.generated) && res.data.generated.length > 0) {
            setStream((prev) => [...prev, ...res.data.generated].slice(-40));
          }
        } catch (err) {
          setError(extractErrorMessage(err));
          setStatus('PAUSED');
        }
      }, intervalMs);
    }
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
    };
  }, [status, speed, selectedEquipmentId]);

  const handleStart = async () => {
    if (!selectedEquipmentId) return;
    setError(null);
    setControlBusy(true);
    try {
      const res = await api.post('/api/replay/start', {
        equipment_id: selectedEquipmentId,
        scenario: selectedScenario,
        speed_multiplier: speed,
        batch_size: 4,
      });
      setStatus(res.data.state.status);
      setStepCount(res.data.state.step);
      setTrustStatus(res.data.trust_assessment?.overall_trust_status || 'ACCEPTABLE');
      setStream((prev) => [...prev, ...(res.data.generated || [])].slice(-40));
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setControlBusy(false);
    }
  };

  const handlePause = async () => {
    if (!selectedEquipmentId) return;
    setError(null);
    setControlBusy(true);
    try {
      const res = await api.post(`/api/replay/pause/${selectedEquipmentId}`);
      setStatus(res.data.status);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setControlBusy(false);
    }
  };

  const handleResume = async () => {
    if (!selectedEquipmentId) return;
    setError(null);
    setControlBusy(true);
    try {
      const res = await api.post(`/api/replay/resume/${selectedEquipmentId}`);
      setStatus(res.data.status);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setControlBusy(false);
    }
  };

  const handleStop = async () => {
    if (!selectedEquipmentId) return;
    setError(null);
    setControlBusy(true);
    try {
      const res = await api.post(`/api/replay/stop/${selectedEquipmentId}`);
      setStatus(res.data.status);
      setStepCount(0);
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setControlBusy(false);
    }
  };

  const handleSpeedChange = async (newSpeed: number) => {
    setError(null);
    if (!selectedEquipmentId) {
      setSpeed(newSpeed);
      return;
    }
    try {
      await api.post(`/api/replay/speed/${selectedEquipmentId}?speed_multiplier=${newSpeed}`);
      setSpeed(newSpeed);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const chartData = stream.map((m, idx) => ({
    idx: idx + 1,
    time: new Date(m.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    temperature: m.temperature,
    vibration: m.vibration,
    rpm: m.rpm,
    current: m.current,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Demo Replay Lab (Synthetic Telemetry)</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Stream repeatable scenarios labelled REPLAY / SYNTHETIC while preserving original_timestamp separately from replay_timestamp.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge value={status} />
          <StatusBadge value={trustStatus} />
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      <Panel title="Replay Controls & Scenario Selector" subtitle={`Current step: ${stepCount} • Data tag: REPLAY / SYNTHETIC`}>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-end text-xs">
          <div className="lg:col-span-5">
            <label className="text-slate-400 block mb-1">Repeatable Demonstration Scenario</label>
            <select
              value={selectedScenario}
              onChange={(e) => setSelectedScenario(e.target.value)}
              className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2"
            >
              {scenarios.map((s) => (
                <option key={s.id} value={s.id}>{s.label}</option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <label className="text-slate-400 block mb-1">Speed ({speed}x)</label>
            <select
              value={speed}
              onChange={(e) => handleSpeedChange(Number(e.target.value))}
              className="w-full bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2"
            >
              <option value={0.5}>0.5x</option>
              <option value={1}>1.0x</option>
              <option value={2}>2.0x</option>
              <option value={4}>4.0x</option>
            </select>
          </div>

          <div className="lg:col-span-5 flex flex-wrap gap-2">
            <button disabled={controlBusy || !selectedEquipmentId} onClick={handleStart} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold disabled:opacity-60 cursor-pointer">
              <Play className="w-3.5 h-3.5" /> Start
            </button>
            {status === 'RUNNING' ? (
              <button disabled={controlBusy} onClick={handlePause} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-500/20 border border-amber-500/50 text-amber-200 font-medium disabled:opacity-60 cursor-pointer">
                <Pause className="w-3.5 h-3.5" /> Pause
              </button>
            ) : (
              <button onClick={handleResume} disabled={controlBusy || status === 'STOPPED'} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 border border-slate-700 text-slate-200 font-medium disabled:opacity-40 cursor-pointer">
                <RotateCcw className="w-3.5 h-3.5" /> Resume
              </button>
            )}
            <button disabled={controlBusy || status === 'STOPPED'} onClick={handleStop} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-500/20 border border-rose-500/50 text-rose-200 font-medium disabled:opacity-40 cursor-pointer">
              <Square className="w-3.5 h-3.5" /> Stop
            </button>
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel title="Temperature & Current Replay Stream">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={20} />
                <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                <Line type="monotone" dataKey="temperature" name="Temp (°C)" stroke="#38bdf8" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="current" name="Current (A)" stroke="#34d399" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Vibration & RPM Replay Stream">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={20} />
                <YAxis yAxisId="left" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                <Line yAxisId="left" type="monotone" dataKey="vibration" name="Vibration (g)" stroke="#22d3ee" dot={false} strokeWidth={2} />
                <Line yAxisId="right" type="monotone" dataKey="rpm" name="RPM" stroke="#a78bfa" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>

      <Panel title="Replay Provenance Ledger" subtitle="Displays separate original_timestamp and replay_timestamp">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">Original Timestamp</th>
                <th className="py-2 pr-3">Replay Timestamp</th>
                <th className="py-2 pr-3">Temp</th>
                <th className="py-2 pr-3">Vib</th>
                <th className="py-2 pr-3">RPM</th>
                <th className="py-2 pr-3">Current</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {[...stream].reverse().slice(0, 12).map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-3"><StatusBadge value={r.data_source} /></td>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{r.original_timestamp ? new Date(r.original_timestamp).toLocaleTimeString() : '—'}</td>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-300">{r.replay_timestamp ? new Date(r.replay_timestamp).toLocaleTimeString() : '—'}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.temperature ?? 'NULL'}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.vibration ?? 'NULL'}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.rpm ?? 'NULL'}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.current ?? 'NULL'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
