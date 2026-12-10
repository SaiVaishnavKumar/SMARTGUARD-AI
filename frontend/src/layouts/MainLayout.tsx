import React, { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileBarChart,
  FlaskConical,
  LayoutDashboard,
  Layers,
  LogIn,
  LogOut,
  Menu,
  PlayCircle,
  Search,
  Settings as SettingsIcon,
  ShieldCheck,
  Sparkles,
  UserCircle2,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { useAppContext } from '../hooks/useAppContext';
import { ErrorBanner, StatusBadge } from '../components/ui';
import { extractErrorMessage } from '../services/api';

export const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/equipment', label: 'Equipment', icon: Cpu },
  { to: '/monitoring', label: 'Live Monitoring', icon: Activity },
  { to: '/sensor-trust', label: 'Sensor Trust Center', icon: ShieldCheck },
  { to: '/diagnostics', label: 'AI Diagnostics', icon: Sparkles },
  { to: '/datasets', label: 'Dataset Studio', icon: Database },
  { to: '/replay', label: 'Replay Lab', icon: PlayCircle },
  { to: '/fault-injection', label: 'Fault Injection Lab', icon: FlaskConical },
  { to: '/copilot', label: 'Maintenance Copilot', icon: Bot },
  { to: '/alerts', label: 'Alerts & Logs', icon: AlertTriangle },
  { to: '/reports', label: 'Reports & Evaluation', icon: FileBarChart },
  { to: '/models', label: 'Model Registry', icon: Layers },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
];

export function MainLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [loginLoading, setLoginLoading] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const location = useLocation();
  const {
    equipmentList,
    selectedEquipmentId,
    setSelectedEquipmentId,
    apiConnected,
    openAlertsCount,
    globalSearch,
    setGlobalSearch,
    user,
    loginDemo,
    logout,
    phaseStatus,
  } = useAppContext();

  const currentNav = NAV_ITEMS.find((n) => n.to === location.pathname) || NAV_ITEMS[0];
  const selectedEquipment = equipmentList.find((e) => e.id === selectedEquipmentId) || equipmentList[0];

  const handleDemoLogin = async () => {
    setLoginLoading(true);
    setLoginError(null);
    try {
      await loginDemo();
    } catch (err) {
      setLoginError(extractErrorMessage(err));
    } finally {
      setLoginLoading(false);
    }
  };

  useEffect(() => {
    if (!mobileOpen) return;

    const previousOverflow = document.body.style.overflow;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };

    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [mobileOpen]);

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#0b1220] border-r border-slate-800/90">
      <div className="h-14 px-3.5 flex items-center justify-between border-b border-slate-800/80">
        <Link to="/" className="flex items-center gap-2.5 overflow-hidden">
          <div className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-500/40 flex items-center justify-center shrink-0">
            <ShieldCheck className="w-4 h-4 text-cyan-400" />
          </div>
          {!collapsed && (
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight text-slate-100">SMARTGUARD AI</div>
              <div className="text-[10px] text-cyan-400 font-medium tracking-wider uppercase">
                Trust-Aware PdM
              </div>
            </div>
          )}
        </Link>
        <button
          onClick={() => setCollapsed((c) => !c)}
          aria-label="Toggle sidebar"
          className="hidden lg:flex p-1.5 rounded-md text-slate-400 hover:text-slate-100 hover:bg-slate-800/70 cursor-pointer"
        >
          {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={() => setMobileOpen(false)}
              title={collapsed ? item.label : undefined}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium transition-colors ${
                  isActive
                    ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              {!collapsed && <span className="truncate">{item.label}</span>}
              {!collapsed && item.to === '/alerts' && openAlertsCount > 0 && (
                <span className="ml-auto px-1.5 py-0.5 text-[10px] rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/30">
                  {openAlertsCount}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="p-3 border-t border-slate-800/80 text-[11px] text-slate-400">
        {!collapsed ? (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span>Phase Mode</span>
              <span className="text-cyan-300 font-medium">Phase I Demo</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Hardware</span>
              <span className={phaseStatus.physical_hardware_connected ? 'text-emerald-400' : 'text-slate-400'}>
                {phaseStatus.physical_hardware_connected ? 'ESP32 Online' : 'Not Connected'}
              </span>
            </div>
          </div>
        ) : (
          <div className="flex justify-center" title="Phase I Software Demonstration">
            <Cpu className="w-4 h-4 text-cyan-400" />
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#080d16] text-slate-100">
      {/* Desktop Sidebar */}
      <aside className={`hidden lg:block shrink-0 transition-all duration-200 ${collapsed ? 'w-16' : 'w-60'}`}>
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <aside
            id="mobile-navigation"
            role="dialog"
            aria-modal="true"
            aria-label="Main navigation"
            className="h-full w-64 max-w-[85vw] shrink-0"
          >
            {sidebarContent}
          </aside>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="flex min-w-0 flex-1 items-start justify-end bg-black/60 p-4 text-slate-200"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 min-h-14 bg-[#0b1220]/95 backdrop-blur border-b border-slate-800/90 px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              aria-expanded={mobileOpen}
              aria-controls="mobile-navigation"
              className="lg:hidden p-1.5 rounded-md text-slate-300 hover:bg-slate-800"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-1.5 text-xs text-slate-400 truncate">
              <Link to="/" className="hover:text-slate-200">
                SMARTGUARD AI
              </Link>
              <span>/</span>
              <span className="text-slate-100 font-medium truncate">{currentNav.label}</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Search */}
            <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#080d16] border border-slate-800 text-xs w-48">
              <Search className="w-3.5 h-3.5 text-slate-500" />
              <input
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                placeholder="Search assets, alerts..."
                className="bg-transparent outline-none text-slate-200 placeholder:text-slate-500 w-full"
              />
            </div>

            {/* Active Asset Selector */}
            {equipmentList.length > 0 && (
              <select
                value={selectedEquipmentId ?? ''}
                onChange={(e) => setSelectedEquipmentId(Number(e.target.value))}
                className="hidden sm:block bg-[#080d16] border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 outline-none focus:border-cyan-500/60"
                title="Active Equipment Context"
              >
                {equipmentList.map((eq) => (
                  <option key={eq.id} value={eq.id}>
                    {eq.equipment_code} — {eq.name}
                  </option>
                ))}
              </select>
            )}

            {/* Global Data-Source Indicator */}
            <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#080d16] border border-slate-800 text-[11px]">
              <span className="text-slate-400">Source:</span>
              <StatusBadge value={selectedEquipment?.data_source_mode || 'DEMO'} />
            </div>

            {/* API Connection Status */}
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-medium ${
                apiConnected
                  ? 'bg-emerald-950/50 border-emerald-800/60 text-emerald-300'
                  : 'bg-rose-950/50 border-rose-800/60 text-rose-300'
              }`}
              title="Backend API Health Status"
            >
              {apiConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">{apiConnected ? 'API Online' : 'API Offline'}</span>
            </div>

            {/* Notification Bell */}
            <Link
              to="/alerts"
              className="relative p-1.5 rounded-lg border border-slate-800 bg-[#080d16] text-slate-300 hover:text-cyan-300"
              title="View Active Alerts"
            >
              <Bell className="w-4 h-4" />
              {openAlertsCount > 0 && (
                <span className="absolute -top-1 -right-1 px-1 min-w-4 h-4 rounded-full bg-rose-600 text-[10px] font-bold text-white flex items-center justify-center">
                  {openAlertsCount}
                </span>
              )}
            </Link>

            {/* User Profile */}
            {user ? (
              <div className="flex items-center gap-2 pl-2 border-l border-slate-800">
                <UserCircle2 className="w-4 h-4 text-cyan-400" />
                <span className="hidden md:inline text-xs text-slate-200 max-w-28 truncate">{user.full_name}</span>
                <button
                  onClick={logout}
                  className="p-1.5 rounded-md text-slate-400 hover:text-rose-300 hover:bg-slate-800 cursor-pointer"
                  title="Sign out"
                >
                  <LogOut className="w-3.5 h-3.5" />
                </button>
              </div>
            ) : (
              <button
                onClick={handleDemoLogin}
                disabled={loginLoading}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/40 text-xs font-medium text-cyan-300 disabled:opacity-60 cursor-pointer"
                title="Sign in as Lead Reliability Engineer"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{loginLoading ? 'Signing in...' : 'Engineer Sign-In'}</span>
              </button>
            )}
          </div>
        </header>

        {loginError && (
          <div className="px-4 lg:px-6 pt-3">
            <ErrorBanner message={loginError} />
          </div>
        )}

        {/* Global Phase I Transparency Banner */}
        <div className="bg-[#0b1322] border-b border-slate-800/70 px-4 lg:px-6 py-1.5 text-[11px] text-slate-400 flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong className="text-cyan-300 font-medium">PHASE I SOFTWARE DEMONSTRATION</strong> — Synthetic, Replay,
            Manual, and Uploaded datasets are explicitly provenance-tagged. No physical ESP32 hardware is claimed connected.
          </span>
          <span className="text-slate-500">Trust-Gated PdM • Explainable ML • Evidence-Grounded RAG</span>
        </div>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
