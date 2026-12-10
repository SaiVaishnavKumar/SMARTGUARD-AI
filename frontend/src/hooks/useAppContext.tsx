import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
import { Equipment } from '../types';

interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: string;
}

interface AppContextValue {
  equipmentList: Equipment[];
  selectedEquipmentId: number | null;
  setSelectedEquipmentId: (id: number) => void;
  refreshEquipment: () => Promise<void>;
  apiConnected: boolean;
  openAlertsCount: number;
  refreshHeaderStatus: () => Promise<void>;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;
  user: AuthUser | null;
  loginDemo: () => Promise<void>;
  logout: () => void;
  phaseStatus: { phase: string; physical_hardware_connected: boolean; registered_devices: number };
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [equipmentList, setEquipmentList] = useState<Equipment[]>([]);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<number | null>(null);
  const [apiConnected, setApiConnected] = useState<boolean>(false);
  const [openAlertsCount, setOpenAlertsCount] = useState<number>(0);
  const [globalSearch, setGlobalSearch] = useState<string>('');
  const [user, setUser] = useState<AuthUser | null>(null);
  const [phaseStatus, setPhaseStatus] = useState({
    phase: 'PHASE_I_SOFTWARE_DEMO',
    physical_hardware_connected: false,
    registered_devices: 0,
  });

  const refreshEquipment = useCallback(async () => {
    try {
      const res = await api.get<Equipment[]>('/api/equipment');
      setEquipmentList(res.data);
      if (res.data.length > 0) {
        setSelectedEquipmentId((prev) => (prev && res.data.some((e) => e.id === prev) ? prev : res.data[0].id));
      }
    } catch {
      // handled via apiConnected
    }
  }, []);

  const refreshHeaderStatus = useCallback(async () => {
    try {
      const [healthRes, dashRes] = await Promise.all([
        api.get('/api/health'),
        api.get('/api/dashboard/summary'),
      ]);
      setApiConnected(healthRes.data?.status === 'ok');
      setOpenAlertsCount(dashRes.data?.kpis?.active_alerts ?? 0);
      if (dashRes.data?.hardware_phase_status) {
        setPhaseStatus(dashRes.data.hardware_phase_status);
      }
    } catch {
      setApiConnected(false);
    }
  }, []);

  const loginDemo = useCallback(async () => {
    const res = await api.post('/api/auth/login', {
      email: 'engineer@smartguard.ai',
      password: 'SmartGuard@2026',
    });
    if (typeof globalThis.localStorage !== 'undefined') {
      globalThis.localStorage.setItem('smartguard_token', res.data.access_token);
    }
    setUser(res.data.user);
  }, []);

  const logout = useCallback(() => {
    if (typeof globalThis.localStorage !== 'undefined') {
      globalThis.localStorage.removeItem('smartguard_token');
    }
    setUser(null);
  }, []);

  useEffect(() => {
    refreshEquipment();
    refreshHeaderStatus();
    const token =
      typeof globalThis.localStorage !== 'undefined'
        ? globalThis.localStorage.getItem('smartguard_token')
        : null;
    if (token) {
      api
        .get('/api/auth/me')
        .then((r) => setUser(r.data))
        .catch(() => {
          if (typeof globalThis.localStorage !== 'undefined') {
            globalThis.localStorage.removeItem('smartguard_token');
          }
        });
    }
    const timer = setInterval(refreshHeaderStatus, 15000);
    return () => clearInterval(timer);
  }, [refreshEquipment, refreshHeaderStatus]);

  return (
    <AppContext.Provider
      value={{
        equipmentList,
        selectedEquipmentId,
        setSelectedEquipmentId,
        refreshEquipment,
        apiConnected,
        openAlertsCount,
        refreshHeaderStatus,
        globalSearch,
        setGlobalSearch,
        user,
        loginDemo,
        logout,
        phaseStatus,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useAppContext must be used inside AppProvider');
  return ctx;
}
