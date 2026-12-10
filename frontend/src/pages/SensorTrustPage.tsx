import React, { useEffect, useState } from 'react';
import { RefreshCw, ShieldCheck } from 'lucide-react';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { SensorTrustAssessment } from '../types';
import { ErrorBanner, LoadingState, Panel, StatusBadge } from '../components/ui';

interface QualityEventRow {
  id: number;
  sensor_name: string;
  current_reading: number | null;
  quality_status: string;
  trust_score: number;
  fault_reason: string | null;
  detected_fault_types: string[];
  detection_method: string;
  data_source: string;
  assessed_at: string;
}

export function SensorTrustPage() {
  const { selectedEquipmentId, refreshEquipment } = useAppContext();
  const [assessment, setAssessment] = useState<SensorTrustAssessment | null>(null);
  const [events, setEvents] = useState<QualityEventRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runAssessment = async (persist = true) => {
    if (!selectedEquipmentId) return;
    setLoading(true);
    setError(null);
    try {
      const [aRes, eRes] = await Promise.all([
        api.get<SensorTrustAssessment>(`/api/sensor-trust/assess/${selectedEquipmentId}?window_size=25&persist=${persist}`),
        api.get<QualityEventRow[]>(`/api/sensor-trust/events?equipment_id=${selectedEquipmentId}&limit=30`),
      ]);
      setAssessment(aRes.data);
      setEvents(eRes.data);
      if (persist) await refreshEquipment();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runAssessment(false);
  }, [selectedEquipmentId]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Sensor Trust Intelligence Center</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Independent per-channel data quality assessment across missingness, flatline, spikes, drift, bias, noise, bounds, ROC, and cross-channel physics.
          </p>
        </div>
        <button
          onClick={() => runAssessment(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Re-Assess & Persist Trust
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => runAssessment(false)} />}

      {assessment && (
        <div className="p-4 rounded-xl bg-cyan-950/25 border border-cyan-800/50 text-xs text-cyan-200 flex items-start gap-3">
          <ShieldCheck className="w-5 h-5 text-cyan-400 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold text-cyan-100">
              Overall Asset Trust: {assessment.overall_trust_status} ({assessment.overall_trust_score}/100)
            </div>
            <p className="mt-0.5 text-cyan-200/80">{assessment.trust_disclaimer}</p>
          </div>
        </div>
      )}

      {loading && !assessment ? (
        <LoadingState />
      ) : (
        assessment && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {assessment.channels.map((ch) => (
              <Panel
                key={ch.sensor_name}
                title={`${ch.display_name} (${ch.sensor_name})`}
                subtitle={`Critical Channel: ${ch.is_critical ? 'YES' : 'NO'} • Window: ${ch.window_size} samples`}
                actions={<StatusBadge value={ch.quality_status} />}
              >
                <div className="space-y-3 text-xs">
                  <div className="flex items-end justify-between">
                    <div>
                      <div className="text-slate-400">Current Reading</div>
                      <div className="text-xl font-bold text-slate-100 tabular-nums">
                        {ch.current_reading !== null ? `${ch.current_reading} ${ch.unit}` : 'MISSING / NULL'}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-slate-400">Heuristic Trust Score</div>
                      <div className="text-xl font-bold text-cyan-300 tabular-nums">{ch.trust_score} / 100</div>
                    </div>
                  </div>

                  <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className={`h-full transition-all ${
                        ch.quality_status === 'ACCEPTABLE'
                          ? 'bg-emerald-400'
                          : ch.quality_status === 'DEGRADED'
                          ? 'bg-amber-400'
                          : 'bg-rose-500'
                      }`}
                      style={{ width: `${ch.trust_score}%` }}
                    />
                  </div>

                  <div className="p-2.5 rounded-lg bg-[#0a111d] border border-slate-800 space-y-1">
                    <div>
                      <span className="text-slate-400">Fault Reason: </span>
                      <span className="text-slate-200">{ch.fault_reason || 'No signal integrity fault detected'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Detection Method: </span>
                      <span className="text-slate-300">{ch.detection_method}</span>
                    </div>
                    {ch.detected_fault_types.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {ch.detected_fault_types.map((ft) => (
                          <StatusBadge key={ft} value={ft} />
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </Panel>
            ))}
          </div>
        )
      )}

      <Panel title="Recent Sensor Quality Events" subtitle="Persisted channel-level trust audit trail">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[11px] text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3">Reading</th>
                <th className="py-2 pr-3">Quality</th>
                <th className="py-2 pr-3">Trust Score</th>
                <th className="py-2 pr-3">Fault Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {events.slice(0, 20).map((ev) => (
                <tr key={ev.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{new Date(ev.assessed_at).toLocaleString()}</td>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{ev.sensor_name}</td>
                  <td className="py-2 pr-3 tabular-nums">{ev.current_reading ?? 'NULL'}</td>
                  <td className="py-2 pr-3"><StatusBadge value={ev.quality_status} /></td>
                  <td className="py-2 pr-3 tabular-nums">{ev.trust_score}</td>
                  <td className="py-2 pr-3 text-slate-300">{ev.fault_reason || 'Healthy signal'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
