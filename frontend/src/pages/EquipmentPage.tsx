import React, { useEffect, useState } from 'react';
import { Edit2, History, Plus, Trash2 } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { Equipment, SensorDefinition } from '../types';
import { EmptyState, ErrorBanner, LoadingState, Panel, StatusBadge } from '../components/ui';

export function EquipmentPage() {
  const { equipmentList, refreshEquipment, selectedEquipmentId, setSelectedEquipmentId } = useAppContext();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [editingEq, setEditingEq] = useState<Equipment | null>(null);
  const [historyData, setHistoryData] = useState<Record<string, unknown> | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  // Add equipment form state
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [eqType, setEqType] = useState('Rotating Machinery');
  const [location, setLocation] = useState('Lab Bay A');
  const [freq, setFreq] = useState(1.0);
  const [tempMin, setTempMin] = useState(15);
  const [tempMax, setTempMax] = useState(85);
  const [vibMin, setVibMin] = useState(0.01);
  const [vibMax, setVibMax] = useState(1.2);
  const [rpmMin, setRpmMin] = useState(200);
  const [rpmMax, setRpmMax] = useState(2200);
  const [currMin, setCurrMin] = useState(0.1);
  const [currMax, setCurrMax] = useState(6.0);

  // Add channel state
  const [newChannel, setNewChannel] = useState('temperature');
  const [newDisp, setNewDisp] = useState('');
  const [newUnit, setNewUnit] = useState('C');
  const [newMin, setNewMin] = useState(0);
  const [newMax, setNewMax] = useState(100);
  const [newCritical, setNewCritical] = useState(true);

  const selected = equipmentList.find((e) => e.id === selectedEquipmentId) || equipmentList[0] || null;

  useEffect(() => {
    if (selected) {
      setHistoryData(null);
      setHistoryLoading(true);
      setHistoryError(null);
      api
        .get(`/api/equipment/${selected.id}/history`)
        .then((r) => setHistoryData(r.data))
        .catch((err) => setHistoryError(extractErrorMessage(err)))
        .finally(() => setHistoryLoading(false));
    }
  }, [selected?.id]);

  const handleCreateEquipment = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.post<Equipment>('/api/equipment', {
        equipment_code: code.trim(),
        name: name.trim(),
        equipment_type: eqType.trim(),
        location: location.trim(),
        sampling_frequency_hz: Number(freq),
        data_source_mode: 'MANUAL',
        sensors: [
          {
            channel_name: 'temperature',
            display_name: 'Temperature',
            unit: 'C',
            min_expected: Number(tempMin),
            max_expected: Number(tempMax),
            warning_threshold: Number(tempMax) * 0.85,
            critical_threshold: Number(tempMax) * 0.95,
            sampling_frequency_hz: Number(freq),
            resolution: 0.05,
            max_rate_of_change: 10.0,
            is_critical: true,
          },
          {
            channel_name: 'vibration',
            display_name: 'Vibration',
            unit: 'g',
            min_expected: Number(vibMin),
            max_expected: Number(vibMax),
            warning_threshold: Number(vibMax) * 0.45,
            critical_threshold: Number(vibMax) * 0.75,
            sampling_frequency_hz: 50.0,
            resolution: 0.002,
            max_rate_of_change: 1.5,
            is_critical: true,
          },
          {
            channel_name: 'rpm',
            display_name: 'Shaft Speed',
            unit: 'rpm',
            min_expected: Number(rpmMin),
            max_expected: Number(rpmMax),
            warning_threshold: Number(rpmMax) * 0.9,
            critical_threshold: Number(rpmMax) * 0.98,
            sampling_frequency_hz: 10.0,
            resolution: 1.0,
            max_rate_of_change: 450.0,
            is_critical: true,
          },
          {
            channel_name: 'current',
            display_name: 'Motor Current',
            unit: 'A',
            min_expected: Number(currMin),
            max_expected: Number(currMax),
            warning_threshold: Number(currMax) * 0.75,
            critical_threshold: Number(currMax) * 0.9,
            sampling_frequency_hz: 10.0,
            resolution: 0.01,
            max_rate_of_change: 3.0,
            is_critical: true,
          },
        ],
      });
      await refreshEquipment();
      setSelectedEquipmentId(res.data.id);
      setCode('');
      setName('');
      setShowCreate(false);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleUpdateEquipment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingEq) return;
    setError(null);
    try {
      await api.put(`/api/equipment/${editingEq.id}`, {
        name: editingEq.name,
        equipment_type: editingEq.equipment_type,
        location: editingEq.location,
        operating_status: editingEq.operating_status,
        sampling_frequency_hz: editingEq.sampling_frequency_hz,
      });
      setEditingEq(null);
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleDeleteEquipment = async (id: number) => {
    const target = equipmentList.find((eq) => eq.id === id);
    if (target && !window.confirm(`Delete ${target.equipment_code}? This also removes its associated history.`)) return;
    setError(null);
    try {
      await api.delete(`/api/equipment/${id}`);
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleToggleCritical = async (sensor: SensorDefinition) => {
    try {
      await api.put(`/api/sensors/${sensor.id}`, { is_critical: !sensor.is_critical });
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleAddSensorChannel = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setError(null);
    try {
      await api.post('/api/sensors', {
        equipment_id: selected.id,
        channel_name: newChannel.trim(),
        display_name: newDisp.trim() || newChannel.trim(),
        unit: newUnit.trim(),
        min_expected: Number(newMin),
        max_expected: Number(newMax),
        is_critical: newCritical,
      });
      setNewDisp('');
      await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Equipment Registry</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Configure machine assets, sensor channels, physical operating envelopes, and critical channel flags.
          </p>
        </div>
        <button
          onClick={() => setShowCreate((v) => !v)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          Add Equipment
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {showCreate && (
        <Panel title="Register New Equipment & Sensor Envelopes" subtitle="Each asset maintains independent bounds">
          <form onSubmit={handleCreateEquipment} className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
            <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="Equipment ID (e.g. SG-MOTOR-003)" className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Equipment Name" className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
            <input required value={eqType} onChange={(e) => setEqType(e.target.value)} placeholder="Equipment Type" className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
            <input required value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Location" className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />

            <div>
              <label className="text-slate-400 block mb-1">Temp Min/Max (°C)</label>
              <div className="flex gap-1.5">
                <input type="number" step="0.1" value={tempMin} onChange={(e) => setTempMin(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
                <input type="number" step="0.1" value={tempMax} onChange={(e) => setTempMax(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
              </div>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Vibration Min/Max (g)</label>
              <div className="flex gap-1.5">
                <input type="number" step="0.01" value={vibMin} onChange={(e) => setVibMin(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
                <input type="number" step="0.01" value={vibMax} onChange={(e) => setVibMax(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
              </div>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">RPM Min/Max</label>
              <div className="flex gap-1.5">
                <input type="number" value={rpmMin} onChange={(e) => setRpmMin(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
                <input type="number" value={rpmMax} onChange={(e) => setRpmMax(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
              </div>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Current Min/Max (A) & Freq (Hz)</label>
              <div className="flex gap-1.5">
                <input type="number" step="0.1" value={currMin} onChange={(e) => setCurrMin(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
                <input type="number" step="0.1" value={currMax} onChange={(e) => setCurrMax(Number(e.target.value))} className="w-full bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
                <input type="number" step="0.5" value={freq} onChange={(e) => setFreq(Number(e.target.value))} className="w-20 bg-[#080d16] border border-slate-700 rounded px-2 py-1.5" />
              </div>
            </div>

            <div className="md:col-span-4 flex justify-end gap-2 mt-2">
              <button type="button" onClick={() => setShowCreate(false)} className="px-3 py-1.5 rounded-lg border border-slate-700 text-slate-300 cursor-pointer">
                Cancel
              </button>
              <button type="submit" disabled={loading} className="px-4 py-1.5 rounded-lg bg-cyan-500 text-slate-950 font-semibold cursor-pointer">
                {loading ? 'Saving...' : 'Save Equipment'}
              </button>
            </div>
          </form>
        </Panel>
      )}

      {editingEq && (
        <Panel title={`Edit ${editingEq.equipment_code}`}>
          <form onSubmit={handleUpdateEquipment} className="grid grid-cols-1 md:grid-cols-5 gap-3 text-xs">
            <input value={editingEq.name} onChange={(e) => setEditingEq({ ...editingEq, name: e.target.value })} className="bg-[#080d16] border border-slate-700 rounded px-3 py-2" />
            <input value={editingEq.equipment_type} onChange={(e) => setEditingEq({ ...editingEq, equipment_type: e.target.value })} className="bg-[#080d16] border border-slate-700 rounded px-3 py-2" />
            <input value={editingEq.location} onChange={(e) => setEditingEq({ ...editingEq, location: e.target.value })} className="bg-[#080d16] border border-slate-700 rounded px-3 py-2" />
            <select value={editingEq.operating_status} onChange={(e) => setEditingEq({ ...editingEq, operating_status: e.target.value })} className="bg-[#080d16] border border-slate-700 rounded px-3 py-2">
              <option value="RUNNING">RUNNING</option>
              <option value="IDLE">IDLE</option>
              <option value="MAINTENANCE">MAINTENANCE</option>
            </select>
            <div className="flex gap-2">
              <button type="submit" className="px-3 py-2 rounded bg-cyan-500 text-slate-950 font-semibold cursor-pointer">Save</button>
              <button type="button" onClick={() => setEditingEq(null)} className="px-3 py-2 rounded border border-slate-700 text-slate-300 cursor-pointer">Cancel</button>
            </div>
          </form>
        </Panel>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Panel title="Registered Assets" className="xl:col-span-1">
          {equipmentList.length === 0 ? (
            <EmptyState title="No equipment" description="Add your first asset above." />
          ) : (
            <div className="space-y-2.5">
              {equipmentList.map((eq) => (
                <div
                  key={eq.id}
                  onClick={() => setSelectedEquipmentId(eq.id)}
                  className={`p-3.5 rounded-xl border cursor-pointer transition-colors ${
                    selected?.id === eq.id
                      ? 'bg-[#121d31] border-cyan-500/50'
                      : 'bg-[#0a111d] border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-xs font-mono text-cyan-400">{eq.equipment_code}</div>
                      <div className="text-sm font-semibold text-slate-100">{eq.name}</div>
                      <div className="text-[11px] text-slate-400">{eq.equipment_type}</div>
                    </div>
                    <div className="flex gap-1">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setEditingEq(eq);
                        }}
                        className="p-1.5 rounded text-slate-400 hover:text-cyan-300 hover:bg-slate-800 cursor-pointer"
                        title="Edit equipment"
                      >
                        <Edit2 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteEquipment(eq.id);
                        }}
                        className="p-1.5 rounded text-slate-400 hover:text-rose-400 hover:bg-slate-800 cursor-pointer"
                        title="Delete equipment"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5 mt-2.5">
                    <StatusBadge value={eq.health_status} />
                    <StatusBadge value={eq.trust_status} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <div className="xl:col-span-2 space-y-4">
          {!selected ? (
            <LoadingState label="Select an asset to configure sensors" />
          ) : (
            <>
              <Panel
                title={`Sensor Channels — ${selected.equipment_code} (${selected.name})`}
                subtitle="Equipment-specific expected bounds, thresholds, resolution, and critical gating flags"
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
                      <tr>
                        <th className="py-2 pr-3">Channel</th>
                        <th className="py-2 pr-3">Unit</th>
                        <th className="py-2 pr-3">Expected Range</th>
                        <th className="py-2 pr-3">Warn / Crit</th>
                        <th className="py-2 pr-3">Freq (Hz)</th>
                        <th className="py-2 pr-3">Critical</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {selected.sensors.map((s) => (
                        <tr key={s.id}>
                          <td className="py-2.5 pr-3">
                            <div className="font-medium text-slate-100">{s.display_name}</div>
                            <div className="text-[11px] text-slate-500 font-mono">{s.channel_name}</div>
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-cyan-300">{s.unit}</td>
                          <td className="py-2.5 pr-3 tabular-nums">[{s.min_expected}, {s.max_expected}]</td>
                          <td className="py-2.5 pr-3 tabular-nums">
                            {s.warning_threshold ?? '—'} / {s.critical_threshold ?? '—'}
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums">{s.sampling_frequency_hz}</td>
                          <td className="py-2.5 pr-3">
                            <button
                              onClick={() => handleToggleCritical(s)}
                              className={`px-2 py-0.5 rounded text-[11px] font-medium border cursor-pointer ${
                                s.is_critical
                                  ? 'bg-cyan-950/60 text-cyan-300 border-cyan-700/60'
                                  : 'bg-slate-900 text-slate-400 border-slate-700'
                              }`}
                            >
                              {s.is_critical ? 'Critical' : 'Auxiliary'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <form onSubmit={handleAddSensorChannel} className="mt-4 pt-4 border-t border-slate-800 grid grid-cols-2 md:grid-cols-6 gap-2 text-xs">
                  <input value={newChannel} onChange={(e) => setNewChannel(e.target.value)} placeholder="Channel key" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
                  <input value={newDisp} onChange={(e) => setNewDisp(e.target.value)} placeholder="Display Name" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
                  <input value={newUnit} onChange={(e) => setNewUnit(e.target.value)} placeholder="Unit" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
                  <input type="number" step="0.01" value={newMin} onChange={(e) => setNewMin(Number(e.target.value))} placeholder="Min" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
                  <input type="number" step="0.01" value={newMax} onChange={(e) => setNewMax(Number(e.target.value))} placeholder="Max" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
                  <button type="submit" className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-cyan-300 font-medium cursor-pointer">
                    + Channel
                  </button>
                </form>
              </Panel>

              <Panel
                title="Equipment History Snapshot"
                actions={<History className="w-4 h-4 text-slate-400" />}
              >
                {historyError ? (
                  <ErrorBanner message={historyError} />
                ) : historyLoading ? (
                  <LoadingState label="Loading equipment history..." />
                ) : historyData ? (
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                    <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                      <div className="text-slate-400">Stored Measurements</div>
                      <div className="text-lg font-bold mt-1">{String(historyData.measurements_count ?? 0)}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                      <div className="text-slate-400">Recent Diagnostics</div>
                      <div className="text-lg font-bold mt-1">{Array.isArray(historyData.recent_diagnostics) ? historyData.recent_diagnostics.length : 0}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                      <div className="text-slate-400">Recent Alerts</div>
                      <div className="text-lg font-bold mt-1">{Array.isArray(historyData.recent_alerts) ? historyData.recent_alerts.length : 0}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                      <div className="text-slate-400">Maintenance Logs</div>
                      <div className="text-lg font-bold mt-1">{Array.isArray(historyData.maintenance_logs) ? historyData.maintenance_logs.length : 0}</div>
                    </div>
                  </div>
                ) : (
                  <EmptyState title="No history available" description="No stored history was returned for this equipment." />
                )}
              </Panel>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
