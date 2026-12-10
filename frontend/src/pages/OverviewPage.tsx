import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, extractErrorMessage } from '../services/api';
import { useAppContext } from '../hooks/useAppContext';
import { EmptyState, ErrorBanner, LoadingState, Panel, StatusBadge } from '../components/ui';

interface DashboardSummary {
  kpis: {
    total_equipment: number;
    healthy_equipment: number;
    warning_equipment: number;
    critical_equipment: number;
    active_alerts: number;
    sensor_trust_status: string;
    trust_distribution: Record<string, number>;
    total_measurements: number;
    model_status: string;
    active_models: Array<{ id: number; model_name: string; model_type: string; version: string }>;
  };
  health_distribution: Array<{ name: string; value: number }>;
  selected_equipment_id: number | null;
  telemetry_trends: Array<{
    id: number;
    recorded_at: string;
    temperature: number | null;
    vibration: number | null;
    rpm: number | null;
    current: number | null;
    data_source: string;
  }>;
  equipment_overview: Array<{
    id: number;
    equipment_code: string;
    name: string;
    equipment_type: string;
    location: string;
    operating_status: string;
    health_status: string;
    trust_status: string;
    data_source_mode: string;
    last_updated_at: string | null;
  }>;
  recent_alerts: Array<{
    id: number;
    equipment_id: number;
    severity: string;
    category: string;
    title: string;
    status: string;
    created_at: string;
  }>;
  recent_anomalies: Array<{
    id: number;
    equipment_id: number;
    policy_mode: string;
    outcome: string;
    distinction_category: string;
    overall_trust_status: string;
    summary: string;
    created_at: string;
  }>;
  sensor_quality_summary: Array<{
    equipment_id: number;
    sensor_name: string;
    quality_status: string;
    trust_score: number;
    fault_reason: string | null;
    assessed_at: string;
  }>;
}

const PIE_COLORS = ['#10b981', '#f59e0b', '#f43f5e'];

export function OverviewPage() {
  const { selectedEquipmentId, setSelectedEquipmentId, globalSearch } = useAppContext();
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const q = selectedEquipmentId ? `?equipment_id=${selectedEquipmentId}` : '';
      const res = await api.get<DashboardSummary>(`/api/dashboard/summary${q}`);
      setData(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [selectedEquipmentId]);

  if (loading && !data) return <LoadingState />;
  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!data) return <EmptyState title="No telemetry loaded" description="Seed demo data or add equipment." />;

  const k = data.kpis;
  const chartRows = data.telemetry_trends.map((r) => ({
    ...r,
    time: new Date(r.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
  }));

  const filteredEquipment = data.equipment_overview.filter(
    (e) =>
      !globalSearch ||
      e.equipment_code.toLowerCase().includes(globalSearch.toLowerCase()) ||
      e.name.toLowerCase().includes(globalSearch.toLowerCase()) ||
      e.equipment_type.toLowerCase().includes(globalSearch.toLowerCase())
  );

  const kpiCards = [
    { label: 'Total Equipment', value: k.total_equipment, icon: Cpu, accent: 'text-cyan-400' },
    { label: 'Healthy Equipment', value: k.healthy_equipment, icon: CheckCircle2, accent: 'text-emerald-400' },
    { label: 'Warning Equipment', value: k.warning_equipment, icon: AlertTriangle, accent: 'text-amber-400' },
    { label: 'Critical Equipment', value: k.critical_equipment, icon: ShieldAlert, accent: 'text-rose-400' },
    { label: 'Active Alerts', value: k.active_alerts, icon: AlertTriangle, accent: 'text-amber-300' },
    { label: 'Sensor Trust Status', value: k.sensor_trust_status, icon: ShieldCheck, accent: 'text-cyan-300' },
    { label: 'Total Measurements', value: k.total_measurements.toLocaleString(), icon: Database, accent: 'text-blue-400' },
    { label: 'Model Status', value: k.model_status, icon: Layers, accent: 'text-indigo-300' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-100">Operations Overview</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Real-time condition monitoring, sensor trust gating, and anomaly telemetry across registered assets.
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/80 hover:bg-slate-800 border border-slate-700 text-xs font-medium text-slate-200 cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {/* 8 KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="bg-[#0e1624] border border-slate-800/90 rounded-xl p-3.5 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-medium text-slate-400 leading-tight">{card.label}</span>
                <Icon className={`w-4 h-4 shrink-0 ${card.accent}`} />
              </div>
              <div className="mt-2.5 text-lg font-bold tracking-tight text-slate-100 tabular-nums">
                {card.value}
              </div>
            </div>
          );
        })}
      </div>

      {/* Telemetry Trends & Health Distribution */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Panel
          title="Temperature & Vibration Trends"
          subtitle="Derived from stored telemetry records for selected equipment"
          className="xl:col-span-2"
        >
          {chartRows.length === 0 ? (
            <EmptyState title="No telemetry points" description="Start replay or submit manual readings." />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="h-56">
                <div className="text-[11px] font-medium text-slate-400 mb-1">Temperature (°C)</div>
                <ResponsiveContainer width="100%" height="90%">
                  <AreaChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={24} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} domain={['auto', 'auto']} />
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                    <Area type="monotone" dataKey="temperature" stroke="#38bdf8" fill="#0284c7" fillOpacity={0.2} strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div className="h-56">
                <div className="text-[11px] font-medium text-slate-400 mb-1">Vibration (g)</div>
                <ResponsiveContainer width="100%" height="90%">
                  <LineChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={24} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} domain={['auto', 'auto']} />
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                    <Line type="monotone" dataKey="vibration" stroke="#22d3ee" dot={false} strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="h-52">
                <div className="text-[11px] font-medium text-slate-400 mb-1">Shaft Speed (RPM)</div>
                <ResponsiveContainer width="100%" height="90%">
                  <LineChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={24} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} domain={['auto', 'auto']} />
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                    <Line type="monotone" dataKey="rpm" stroke="#818cf8" dot={false} strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="h-52">
                <div className="text-[11px] font-medium text-slate-400 mb-1">Motor Current (A)</div>
                <ResponsiveContainer width="100%" height="90%">
                  <AreaChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} minTickGap={24} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} domain={['auto', 'auto']} />
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                    <Area type="monotone" dataKey="current" stroke="#34d399" fill="#059669" fillOpacity={0.2} strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </Panel>

        <Panel title="Equipment Health Distribution" subtitle="Stored asset health breakdown">
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.health_distribution}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={48}
                  outerRadius={76}
                  paddingAngle={3}
                >
                  {data.health_distribution.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center mt-2">
            {data.health_distribution.map((h, i) => (
              <div key={h.name} className="bg-[#09101b] border border-slate-800 rounded-lg p-2">
                <div className="text-[11px] text-slate-400">{h.name}</div>
                <div className="text-base font-bold" style={{ color: PIE_COLORS[i] }}>
                  {h.value}
                </div>
              </div>
            ))}
          </div>

          <div className="mt-5 pt-4 border-t border-slate-800">
            <div className="text-xs font-semibold text-slate-200 mb-2">Sensor Quality Summary</div>
            <div className="h-36">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.sensor_quality_summary.slice(0, 6)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="sensor_name" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                  <Bar dataKey="trust_score" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Panel>
      </div>

      {/* Equipment Overview Cards */}
      <Panel
        title="Equipment Overview"
        subtitle="Click an asset to focus charts or inspect sensor configuration"
        actions={
          <Link to="/equipment" className="text-xs text-cyan-400 hover:text-cyan-300 font-medium inline-flex items-center gap-1">
            Manage Registry <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {filteredEquipment.map((eq) => (
            <div
              key={eq.id}
              onClick={() => setSelectedEquipmentId(eq.id)}
              className={`rounded-xl p-4 border transition-colors cursor-pointer ${
                eq.id === data.selected_equipment_id
                  ? 'bg-[#121d31] border-cyan-500/50'
                  : 'bg-[#0a111d] border-slate-800 hover:border-slate-700'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-xs font-mono text-cyan-400">{eq.equipment_code}</div>
                  <div className="text-sm font-semibold text-slate-100 mt-0.5">{eq.name}</div>
                  <div className="text-xs text-slate-400">{eq.equipment_type} • {eq.location}</div>
                </div>
                <StatusBadge value={eq.data_source_mode} />
              </div>

              <div className="grid grid-cols-3 gap-2 mt-4 pt-3 border-t border-slate-800/80 text-xs">
                <div>
                  <div className="text-[10px] text-slate-500 uppercase">Operating</div>
                  <div className="mt-1"><StatusBadge value={eq.operating_status} /></div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-500 uppercase">Health</div>
                  <div className="mt-1"><StatusBadge value={eq.health_status} /></div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-500 uppercase">Sensor Trust</div>
                  <div className="mt-1"><StatusBadge value={eq.trust_status} /></div>
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between text-[11px] text-slate-400">
                <span>
                  Updated: {eq.last_updated_at ? new Date(eq.last_updated_at).toLocaleString() : 'Never'}
                </span>
                <Link
                  to="/equipment"
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedEquipmentId(eq.id);
                  }}
                  className="text-cyan-400 hover:text-cyan-300 font-medium"
                >
                  View details →
                </Link>
              </div>
            </div>
          ))}
        </div>
      </Panel>

      {/* Recent Anomalies & Alert Timeline */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel title="Recent Diagnostics & Anomalies" subtitle="Distinguishes machine abnormalities from sensor faults">
          {data.recent_anomalies.length === 0 ? (
            <EmptyState title="No diagnostic runs yet" description="Run diagnostics from AI Diagnostics to inspect events." />
          ) : (
            <div className="space-y-2.5">
              {data.recent_anomalies.map((d) => (
                <div key={d.id} className="p-3 rounded-lg bg-[#0a111d] border border-slate-800/80 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-cyan-400" />
                      <StatusBadge value={d.outcome} />
                      <StatusBadge value={d.distinction_category} />
                    </div>
                    <span className="text-[11px] text-slate-500 sm:shrink-0">{new Date(d.created_at).toLocaleString()}</span>
                  </div>
                  <p className="text-slate-300 mt-1.5 leading-relaxed">{d.summary}</p>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Alert Timeline" subtitle="Latest operational and sensor quality alerts">
          {data.recent_alerts.length === 0 ? (
            <EmptyState title="No alerts recorded" description="System operating within configured bounds." />
          ) : (
            <div className="space-y-2.5">
              {data.recent_alerts.map((a) => (
                <div key={a.id} className="p-3 rounded-lg bg-[#0a111d] border border-slate-800/80 flex items-start justify-between gap-3 text-xs">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusBadge value={a.severity} />
                      <StatusBadge value={a.category} />
                      <StatusBadge value={a.status} />
                    </div>
                    <div className="break-words font-medium text-slate-100 mt-1.5">{a.title}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">{new Date(a.created_at).toLocaleString()}</div>
                  </div>
                  <Link to="/alerts" className="text-cyan-400 hover:text-cyan-300 shrink-0 font-medium">
                    Manage
                  </Link>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
