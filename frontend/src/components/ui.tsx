import React from 'react';
import { AlertCircle, Inbox, Loader2 } from 'lucide-react';

export function StatusBadge({ value }: { value: string }) {
  const norm = (value || '').toUpperCase();
  let cls = 'bg-slate-800 text-slate-300 border-slate-700';

  if (['HEALTHY', 'ACCEPTABLE', 'NORMAL', 'NORMAL_OPERATION', 'CONNECTED', 'RESOLVED', 'RUNNING', 'OK'].includes(norm)) {
    cls = 'bg-emerald-950/70 text-emerald-300 border-emerald-700/60';
  } else if (['WARNING', 'DEGRADED', 'DEGRADED_INFERENCE', 'ACKNOWLEDGED', 'PAUSED', 'STALE', 'SENSOR_FAULT_ABSTAIN', 'ABSTAIN'].includes(norm)) {
    cls = 'bg-amber-950/70 text-amber-300 border-amber-700/60';
  } else if (['CRITICAL', 'UNRELIABLE', 'ANOMALOUS', 'MACHINE_ANOMALY', 'FAULTY_SENSOR', 'OPEN', 'OFFLINE', 'COMMUNICATION_PROBLEM'].includes(norm)) {
    cls = 'bg-rose-950/70 text-rose-300 border-rose-700/60';
  } else if (['DEMO', 'SYNTHETIC', 'REPLAY', 'PUBLIC_DATASET', 'UPLOADED_DATASET', 'MANUAL'].includes(norm)) {
    cls = 'bg-cyan-950/70 text-cyan-300 border-cyan-700/60';
  }

  return (
    <span className={`inline-flex max-w-full items-center whitespace-normal [overflow-wrap:anywhere] px-2 py-0.5 rounded-md text-[11px] font-medium border tracking-wide ${cls}`}>
      {value}
    </span>
  );
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = '',
}: {
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`bg-[#0e1624] border border-slate-800/90 rounded-xl shadow-sm ${className}`}>
      {(title || actions) && (
        <div className="px-4 sm:px-5 py-3.5 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold text-slate-100 tracking-tight">{title}</h2>}
            {subtitle && <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className="p-4 sm:p-5">{children}</div>
    </section>
  );
}

export function LoadingState({ label = 'Loading telemetry and diagnostic records...' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-12 text-slate-400 text-sm">
      <Loader2 className="w-4 h-4 animate-spin text-cyan-400" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4 border border-dashed border-slate-800 rounded-xl bg-[#0b121e]">
      <Inbox className="w-7 h-7 text-slate-500 mb-2" />
      <p className="text-sm font-medium text-slate-200">{title}</p>
      <p className="text-xs text-slate-400 mt-1 max-w-md">{description}</p>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3 px-4 py-3 rounded-lg bg-rose-950/50 border border-rose-800/60 text-rose-200 text-xs">
      <div className="flex items-center gap-2">
        <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="px-2.5 py-1 rounded bg-rose-900/60 hover:bg-rose-800/70 text-rose-100 font-medium cursor-pointer"
        >
          Retry
        </button>
      )}
    </div>
  );
}
