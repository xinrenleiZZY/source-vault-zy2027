import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';

import AppLayout from './components/AppLayout';
import { useAuth } from './auth/AuthContext';
import { NotificationProvider } from './notifications/NotificationContext';
import { AccountPreferencesProvider } from './account/AccountPreferencesContext';
import { LaunchShell } from './components/AppLoading';
const Login = lazy(() => import('./pages/Login'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const LiveFlowDashboard = lazy(() => import('./pages/LiveFlowDashboard'));
const BrowserStatusPage = lazy(() => import('./pages/BrowserStatus'));
const Campaigns = lazy(() => import('./pages/Campaigns'));
const PricingTemplates = lazy(() => import('./pages/PricingTemplates'));
const ITConfig = lazy(() => import('./pages/ITConfig'));
const AuditLogs = lazy(() => import('./pages/AuditLogs'));
const TaskCenter = lazy(() => import('./pages/TaskCenter'));
const Compare = lazy(() => import('./pages/Compare'));
const Logs = lazy(() => import('./pages/Logs'));
const Customers = lazy(() => import('./pages/Customers'));
const MessageCenter = lazy(() => import('./pages/MessageCenter'));
const CustomerAdmin = lazy(() => import('./pages/CustomerAdmin'));
const SettingsPage = lazy(() => import('./pages/Settings'));
const Images = lazy(() => import('./pages/Images'));
const Phrases = lazy(() => import('./pages/Phrases'));
const KnowledgeBase = lazy(() => import('./pages/KnowledgeBase'));
const Developer = lazy(() => import('./pages/Developer'));
const Help = lazy(() => import('./pages/Help'));
const AccountSettings = lazy(() => import('./pages/AccountSettings'));

function RequireAuth({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return <LaunchShell />;
  }
  if (!user) {
    const back = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?redirect=${back}`} replace />;
  }
  return children;
}

export default function App() {
  return (
    <Suspense
      fallback={<LaunchShell />}
    >
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          element={
            <RequireAuth>
              <AccountPreferencesProvider>
                <NotificationProvider>
                  <AppLayout />
                </NotificationProvider>
              </AccountPreferencesProvider>
            </RequireAuth>
          }
        >
          <Route path="/" element={<Dashboard />} />
          <Route path="/live-flow" element={<LiveFlowDashboard />} />
          <Route path="/monitor" element={<BrowserStatusPage />} />
          <Route path="/campaigns" element={<Campaigns />} />
          <Route path="/pricing-templates" element={<PricingTemplates />} />
          <Route path="/it-config" element={<ITConfig />} />
          <Route path="/audit" element={<AuditLogs />} />
          <Route path="/task-center" element={<TaskCenter />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/logs" element={<Logs />} />
          <Route path="/message-center" element={<MessageCenter />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/customer-admin" element={<CustomerAdmin />} />
          <Route path="/images" element={<Images />} />
          <Route path="/phrases" element={<Phrases />} />
          <Route path="/knowledge" element={<KnowledgeBase />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/help" element={<Help />} />
          <Route path="/developer" element={<Developer />} />
          <Route path="/account/settings" element={<AccountSettings />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
