import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import { AcceptInvitation, Forgot, Login, Register, ResetPassword } from "./pages/AuthPages";
import Dashboard from "./pages/Dashboard";
import Duplicates from "./pages/Duplicates";
import { AnomaliesList, AnomalyDetail } from "./pages/Anomalies";
import { Audit, NotFound, Users } from "./pages/Admin";
import { ImportDetail, ImportsList, ImportWizard } from "./pages/Imports";
import { ReconciliationDetail, ReconciliationsList } from "./pages/Reconciliations";
import Reports from "./pages/Reports";
import Settings, { Profile } from "./pages/Settings";
import Sources from "./pages/Sources";
import Transactions from "./pages/Transactions";

function Private() {
  const { me, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!me) return <Navigate to="/login" replace />;
  return <Layout />;
}

function Home() {
  const { can } = useAuth();
  return can("report.view") ? <Dashboard /> : <Navigate to={can("tx.view") ? "/transactions" : "/profile"} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<Forgot />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/accept-invitation" element={<AcceptInvitation />} />
      <Route element={<Private />}>
        <Route index element={<Home />} />
        <Route path="transactions" element={<Transactions />} />
        <Route path="imports" element={<ImportsList />} />
        <Route path="imports/new" element={<ImportWizard />} />
        <Route path="imports/:id" element={<ImportDetail />} />
        <Route path="reconciliations" element={<ReconciliationsList />} />
        <Route path="reconciliations/:id" element={<ReconciliationDetail />} />
        <Route path="anomalies" element={<AnomaliesList />} />
        <Route path="anomalies/:id" element={<AnomalyDetail />} />
        <Route path="duplicates" element={<Duplicates />} />
        <Route path="reports" element={<Reports />} />
        <Route path="sources" element={<Sources />} />
        <Route path="users" element={<Users />} />
        <Route path="settings" element={<Settings />} />
        <Route path="audit" element={<Audit />} />
        <Route path="profile" element={<Profile />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
