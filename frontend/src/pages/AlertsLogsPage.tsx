import React, { useEffect, useState } from 'react';
import { Check, Plus, Wrench } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { AlertItem } from '../types';
import { EmptyState, ErrorBanner, Panel, StatusBadge } from '../components/ui';

interface MaintenanceLogItem {
  id: number;
  equipment_id: number;
  alert_id: number | null;
  action_type: string;
  performed_by: string;
  human_approved: boolean;
  notes: string;
  outcome: string;
  created_at: string;
}

export function AlertsLogsPage() {
  const { selectedEquipmentId, refreshHeaderStatus, globalSearch } = useAppContext();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [logs, setLogs] = useState<MaintenanceLogItem[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [notesDraft, setNotesDraft] = useState<Record<number, string>>({});
  const [assigneeDraft, setAssigneeDraft] = useState<Record<number, string>>({});
  const [busyAlertId, setBusyAlertId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // Create alert form
  const [title, setTitle] = useState('');
  const [severity, setSeverity] = useState<'INFO' | 'WARNING' | 'CRITICAL'>('WARNING');
  const [category, setCategory] = useState('SENSOR_FAULT');
  const [message, setMessage] = useState('');
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    const qs = statusFilter ? `?status_filter=${statusFilter}` : '';
    const [aRes, lRes] = await Promise.all([
      api.get<AlertItem[]>(`/api/alerts${qs}`),
      api.get<MaintenanceLogItem[]>('/api/maintenance?limit=40'),
    ]);
    setAlerts(aRes.data);
    setLogs(lRes.data);
  };

  useEffect(() => {
    loadAll().catch((err) => setError(extractErrorMessage(err)));
  }, [statusFilter]);

  const handleCreateAlert = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEquipmentId) return;
    setError(null);
    setNotice(null);
    setCreating(true);
    try {
      await api.post('/api/alerts', {
        equipment_id: selectedEquipmentId,
        severity,
        category,
        title: title.trim(),
        message: message.trim() || title.trim(),
      });
      setTitle('');
      setMessage('');
      await loadAll();
      await refreshHeaderStatus();
      setNotice('Alert created.');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setCreating(false);
    }
  };

  const handleAlertAction = async (id: number, action: 'acknowledge' | 'resolve') => {
    setError(null);
    setNotice(null);
    setBusyAlertId(id);
    try {
      await api.post(`/api/alerts/${id}/${action}`, {
        assigned_to: assigneeDraft[id] || 'Reliability Engineer',
        maintenance_notes:
          notesDraft[id] ||
          (action === 'acknowledge'
            ? 'Acknowledged for field inspection.'
            : 'Inspection completed and issue resolved.'),
      });
      await loadAll();
      await refreshHeaderStatus();
      setNotice(action === 'acknowledge' ? 'Alert acknowledged and assigned.' : 'Alert resolved and maintenance log updated.');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setBusyAlertId(null);
    }
  };

  const filteredAlerts = alerts.filter(
    (a) =>
      !globalSearch ||
      a.title.toLowerCase().includes(globalSearch.toLowerCase()) ||
      a.category.toLowerCase().includes(globalSearch.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Alerts & Maintenance Logs</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Track sensor faults separately from machine anomalies; acknowledge, assign inspections, and resolve with audit history.
          </p>
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="bg-[#0e1624] border border-slate-700 rounded-lg px-3 py-2 text-xs">
          <option value="">All Alert Statuses</option>
          <option value="OPEN">OPEN</option>
          <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
          <option value="RESOLVED">RESOLVED</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && (
        <div role="status" className="px-4 py-2.5 rounded-lg bg-emerald-950/50 border border-emerald-700/60 text-emerald-200 text-xs">
          {notice}
        </div>
      )}

      <Panel title="Create Manual Alert" subtitle="Log an inspection or sensor warning">
        <form onSubmit={handleCreateAlert} className="grid grid-cols-1 md:grid-cols-5 gap-2.5 text-xs">
          <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Alert Title" className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
          <select value={severity} onChange={(e) => setSeverity(e.target.value as typeof severity)} className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2">
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2">
            <option value="SENSOR_FAULT">SENSOR_FAULT</option>
            <option value="MACHINE_ANOMALY">MACHINE_ANOMALY</option>
            <option value="CRITICAL_READING">CRITICAL_READING</option>
            <option value="COMMUNICATION_FAILURE">COMMUNICATION_FAILURE</option>
            <option value="MODEL_WARNING">MODEL_WARNING</option>
          </select>
          <input value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Details / Evidence" className="bg-[#080d16] border border-slate-700 rounded-lg px-3 py-2" />
          <button type="submit" disabled={creating || !selectedEquipmentId} className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold px-3 py-2 disabled:opacity-60 cursor-pointer">
            <Plus className="w-3.5 h-3.5" /> {creating ? 'Creating...' : 'Create Alert'}
          </button>
        </form>
      </Panel>

      <Panel title="Operational & Sensor Alerts">
        {filteredAlerts.length === 0 ? (
          <EmptyState title="No alerts match filter" description="All alerts are cleared or adjust filter." />
        ) : (
          <div className="space-y-3">
            {filteredAlerts.map((a) => (
              <div key={a.id} className="p-4 rounded-xl bg-[#0a111d] border border-slate-800 space-y-2.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge value={a.severity} />
                    <StatusBadge value={a.category} />
                    <StatusBadge value={a.status} />
                    <span className="font-semibold text-slate-100 text-sm">{a.title}</span>
                  </div>
                  <span className="text-[11px] text-slate-500">{new Date(a.created_at).toLocaleString()}</span>
                </div>
                <p className="text-slate-300">{a.message}</p>

                {a.status !== 'RESOLVED' && (
                  <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-800/80">
                    <input
                      value={assigneeDraft[a.id] ?? a.assigned_to ?? ''}
                      onChange={(e) => setAssigneeDraft({ ...assigneeDraft, [a.id]: e.target.value })}
                      placeholder="Assign technician"
                      className="bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5"
                    />
                    <input
                      value={notesDraft[a.id] ?? a.maintenance_notes ?? ''}
                      onChange={(e) => setNotesDraft({ ...notesDraft, [a.id]: e.target.value })}
                      placeholder="Inspection / maintenance notes"
                      className="flex-1 min-w-48 bg-[#080d16] border border-slate-700 rounded px-2.5 py-1.5"
                    />
                    {a.status === 'OPEN' && (
                      <button disabled={busyAlertId === a.id} onClick={() => handleAlertAction(a.id, 'acknowledge')} className="px-3 py-1.5 rounded bg-amber-500/20 border border-amber-500/40 text-amber-200 font-medium disabled:opacity-60 cursor-pointer">
                        {busyAlertId === a.id ? 'Saving...' : 'Acknowledge'}
                      </button>
                    )}
                    <button disabled={busyAlertId === a.id} onClick={() => handleAlertAction(a.id, 'resolve')} className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-emerald-500/20 border border-emerald-500/40 text-emerald-200 font-medium disabled:opacity-60 cursor-pointer">
                      <Check className="w-3.5 h-3.5" /> Resolve
                    </button>
                  </div>
                )}

                {a.resolution_history.length > 0 && (
                  <div className="text-[11px] text-slate-400 space-y-0.5 pt-1">
                    {a.resolution_history.map((h, i) => (
                      <div key={i}>• [{h.action}] {h.actor}: {h.notes} ({new Date(h.timestamp).toLocaleTimeString()})</div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Panel>

      <Panel title="Maintenance Activity Logs" actions={<Wrench className="w-4 h-4 text-cyan-400" />}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Time</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Performed By</th>
                <th className="py-2 pr-3">Outcome</th>
                <th className="py-2 pr-3">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{l.action_type}</td>
                  <td className="py-2 pr-3">{l.performed_by}</td>
                  <td className="py-2 pr-3"><StatusBadge value={l.outcome} /></td>
                  <td className="py-2 pr-3 text-slate-300">{l.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
