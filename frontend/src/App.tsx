import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider } from './hooks/useAppContext';
import { MainLayout } from './layouts/MainLayout';
import { OverviewPage } from './pages/OverviewPage';
import { EquipmentPage } from './pages/EquipmentPage';
import { LiveMonitoringPage } from './pages/LiveMonitoringPage';
import { SensorTrustPage } from './pages/SensorTrustPage';
import { DiagnosticsPage } from './pages/DiagnosticsPage';
import { DatasetStudioPage } from './pages/DatasetStudioPage';
import { ReplayLabPage } from './pages/ReplayLabPage';
import { FaultInjectionPage } from './pages/FaultInjectionPage';
import { CopilotPage } from './pages/CopilotPage';
import { AlertsLogsPage } from './pages/AlertsLogsPage';
import { ReportsEvaluationPage } from './pages/ReportsEvaluationPage';
import { ModelRegistryPage } from './pages/ModelRegistryPage';
import { SettingsPage } from './pages/SettingsPage';

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<MainLayout />}>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/equipment" element={<EquipmentPage />} />
            <Route path="/monitoring" element={<LiveMonitoringPage />} />
            <Route path="/sensor-trust" element={<SensorTrustPage />} />
            <Route path="/diagnostics" element={<DiagnosticsPage />} />
            <Route path="/datasets" element={<DatasetStudioPage />} />
            <Route path="/replay" element={<ReplayLabPage />} />
            <Route path="/fault-injection" element={<FaultInjectionPage />} />
            <Route path="/copilot" element={<CopilotPage />} />
            <Route path="/alerts" element={<AlertsLogsPage />} />
            <Route path="/reports" element={<ReportsEvaluationPage />} />
            <Route path="/models" element={<ModelRegistryPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
