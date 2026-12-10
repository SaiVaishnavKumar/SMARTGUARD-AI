import React, { useEffect, useState } from 'react';
import { Cpu, Plus, Shield } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { DeviceItem } from '../types';
import { ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface AuditRow {
  id: number;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  created_at: string;
}

export function SettingsPage() {
  const { equipmentList } = useAppContext();
  const [devices, setDevices] = useState<DeviceItem[]>([]);
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [deviceId, setDeviceId] = useState('SG-ESP32-003');
  const [equipmentId, setEquipmentId] = useState<number>(equipmentList[0]?.id || 1);
  const [authToken, setAuthToken] = useState('');
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    const [dRes, aRes] = await Promise.all([
      api.get<DeviceItem[]>('/api/devices'),
      api.get<AuditRow[]>('/api/auth/audit-logs?limit=25'),
    ]);
    setDevices(dRes.data);
    setAudits(aRes.data);
  };

  useEffect(() => {
    loadAll().catch((err) => setError(extractErrorMessage(err)));
  }, []);

  const handleRegisterDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSaving(true);
    try {
      await api.post('/api/devices', {
        device_id: deviceId.trim(),
        equipment_id: equipmentId,
        auth_token: authToken,
      });
      setDeviceId(`SG-ESP32-00${devices.length + 2}`);
      setAuthToken('');
      await loadAll();
      setNotice('Device registered and linked to the selected equipment.');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Settings & Phase II Hardware Readiness</h1>
        <p className="text-xs text-slate-400 mt-0.5">
          ESP32 device registry, packet ingestion schema, and system security audit logs.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && (
        <div role="status" className="px-4 py-2.5 rounded-lg bg-emerald-950/50 border border-emerald-700/60 text-emerald-200 text-xs">
          {notice}
        </div>
      )}

      <div className="p-4 rounded-xl bg-[#0e1624] border border-cyan-800/50 text-xs text-slate-300">
        <div className="font-semibold text-cyan-300">Phase II Hardware Integration Status</div>
        <p className="mt-1">
          Devices below are pre-configured for future ESP32 + ADXL345 + DS18B20 + A3144 + INA219/ACS712 telemetry over authenticated HTTPS (`POST /api/devices/ingest`). During Phase I software demonstration, physical nodes remain OFFLINE unless packets are explicitly posted.
        </p>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Panel title="ESP32 Device Registry" actions={<Cpu className="w-4 h-4 text-cyan-400" />}>
          <form onSubmit={handleRegisterDevice} className="grid grid-cols-1 sm:grid-cols-4 gap-2 mb-4 text-xs">
            <input required value={deviceId} onChange={(e) => setDeviceId(e.target.value)} placeholder="Device ID" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
            <select value={equipmentId} onChange={(e) => setEquipmentId(Number(e.target.value))} className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5">
              {equipmentList.map((eq) => (
                <option key={eq.id} value={eq.id}>{eq.equipment_code}</option>
              ))}
            </select>
            <input required minLength={8} type="password" autoComplete="new-password" value={authToken} onChange={(e) => setAuthToken(e.target.value)} placeholder="Device Token (8+ chars)" className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5" />
            <button type="submit" disabled={saving} className="inline-flex items-center justify-center gap-1 rounded bg-cyan-500 text-slate-950 font-semibold px-3 py-1.5 disabled:opacity-60 cursor-pointer">
              <Plus className="w-3.5 h-3.5" /> {saving ? 'Registering...' : 'Register'}
            </button>
          </form>

          <div className="space-y-2.5 text-xs">
            {devices.map((d) => (
              <div key={d.id} className="p-3 rounded-lg bg-[#0a111d] border border-slate-800">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-cyan-300">{d.device_id}</span>
                  <StatusBadge value={d.status} />
                </div>
                <div className="text-[11px] text-slate-400 mt-1">
                  Hardware: {d.hardware_type} • Firmware: {d.firmware_version} • Last Seq: {d.last_sequence_number ?? 'None'}
                </div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  Sensors: {Object.entries(d.sensor_mapping).map(([k, v]) => `${k}=${v}`).join(', ')}
                </div>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Expected ESP32 HTTPS Telemetry Contract" subtitle="POST /api/devices/ingest with X-Device-Token header">
          <pre className="p-3.5 rounded-lg bg-[#080d16] border border-slate-800 text-[11px] font-mono text-cyan-200 overflow-x-auto">
{`{
  "device_id": "SG-ESP32-001",
  "sequence_number": 101,
  "timestamp": "2026-12-10T18:30:00Z",
  "firmware_version": "1.0.0",
  "temperature": 35.4,
  "vibration": 0.18,
  "rpm": 1450,
  "current": 0.65,
  "units": {
    "temperature": "C",
    "vibration": "g",
    "rpm": "rpm",
    "current": "A"
  }
}`}
          </pre>
        </Panel>
      </div>

      <Panel title="System Security & Action Audit Log" actions={<Shield className="w-4 h-4 text-cyan-400" />}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Actor</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Entity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {audits.map((a) => (
                <tr key={a.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{new Date(a.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-3 text-slate-200">{a.actor}</td>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{a.action}</td>
                  <td className="py-2 pr-3 text-slate-400">{a.entity_type} #{a.entity_id ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
