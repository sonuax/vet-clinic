import { Navigate, Route, Routes } from 'react-router-dom'
import type { Role } from './api/auth'
import { AppLayout } from './components/AppLayout'
import { TABS, tabUrl } from './components/navigation'
import { ProtectedRoute } from './components/ProtectedRoute'
import LoginPage from './pages/LoginPage'
import PlaceholderPage from './pages/PlaceholderPage'
import AdminDashboard from './pages/admin/AdminDashboard'
import OwnerDashboard from './pages/owner/OwnerDashboard'
import VetDashboard from './pages/vet/VetDashboard'

const HOME_PAGES: Record<Role, React.ReactNode> = {
  OWNER: <OwnerDashboard />,
  VET: <VetDashboard />,
  ADMIN: <AdminDashboard />,
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      {(Object.keys(TABS) as Role[]).map((role) => (
        <Route key={role} element={<ProtectedRoute role={role} />}>
          <Route element={<AppLayout />}>
            {TABS[role].map((tab) => (
              <Route
                key={tab.path}
                path={tabUrl(role, tab.path)}
                element={tab.path ? <PlaceholderPage title={tab.label} /> : HOME_PAGES[role]}
              />
            ))}
          </Route>
        </Route>
      ))}
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}
