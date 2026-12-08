import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { LICENSE_SCREENS } from "./api";
import { useSession } from "./session";
import Accounts, { AccountDetail } from "./pages/Accounts";
import Login, { SetPassword } from "./pages/Login";
import Alerts from "./pages/Alerts";
import Audit from "./pages/Audit";
import Billing from "./pages/Billing";
import Dashboard from "./pages/Dashboard";
import Overview from "./pages/Overview";
import Purchase from "./pages/Purchase";
import Renewal from "./pages/Renewal";
import Seats from "./pages/Seats";
import Users from "./pages/Users";
import Utilization from "./pages/Utilization";

// Overview and Accounts show live TA'AL data. The license/billing/seat/alert/audit screens (pages/*.tsx) are only routed
// when the server version is built with VITE_LICENSE_SCREENS=on (see docs/deployment.md); TA'AL's API has no data for them yet.
export default function App() {
  const { user, ready } = useSession();
  return (
    <Routes>
      <Route path="/set-password" element={<SetPassword />} />
      {!ready ? (
        <Route path="*" element={<div className="login"><Loading /></div>} />
      ) : !user ? (
        <Route path="*" element={<Login />} />
      ) : (
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="accounts" element={<Accounts />} />
          <Route path="accounts/:id" element={<AccountDetail />} />
          {LICENSE_SCREENS && (
            <>
              <Route path="portfolio" element={<Dashboard />} />
              <Route path="purchase" element={<Purchase />} />
              <Route path="seats" element={<Seats />} />
              <Route path="utilization" element={<Utilization />} />
              <Route path="billing" element={<Billing />} />
              <Route path="renewal" element={<Renewal />} />
              <Route path="audit" element={<Audit />} />
              <Route path="alerts" element={<Alerts />} />
              <Route path="users" element={<Users />} />
            </>
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      )}
    </Routes>
  );
}
