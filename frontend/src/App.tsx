import { Navigate, Route, Routes } from 'react-router-dom'
import type { Role } from './api/auth'
import { AppLayout } from './components/AppLayout'
import { TABS, tabUrl } from './components/navigation'
import { ProtectedRoute } from './components/ProtectedRoute'
import LoginPage from './pages/LoginPage'
import PlaceholderPage from './pages/PlaceholderPage'
import AppointmentsPage from './pages/owner/AppointmentsPage'
import PetsPage from './pages/owner/PetsPage'
import BookingPage from './pages/owner/BookingPage'
import PetPage from './pages/owner/PetPage'
import RemindersPage from './pages/owner/RemindersPage'
import AdminDashboard from './pages/admin/AdminDashboard'
import OwnerDashboard from './pages/owner/OwnerDashboard'
import MedicalCardPage from './pages/vet/MedicalCardPage'
import RecordsPage from './pages/vet/RecordsPage'
import VetDashboard from './pages/vet/VetDashboard'

const HOME_PAGES: Record<Role, React.ReactNode> = {
  OWNER: <OwnerDashboard />,
  VET: <VetDashboard />,
  ADMIN: <AdminDashboard />,
}

/** Готові вкладки, крім головної; решта — заглушки */
const TAB_PAGES: Partial<Record<Role, Record<string, React.ReactNode>>> = {
  OWNER: { pets: <PetsPage />, appointments: <AppointmentsPage />, reminders: <RemindersPage /> },
  VET: { records: <RecordsPage /> },
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      {(Object.keys(TABS) as Role[]).map((role) => (
        <Route key={role} element={<ProtectedRoute role={role} />}>
          <Route element={<AppLayout />}>
            {role === 'OWNER' && (
              <>
                <Route path="/owner/pets/:petId" element={<PetPage />} />
                <Route path="/owner/appointments/new" element={<BookingPage />} />
              </>
            )}
            {role === 'VET' && <Route path="/vet/records/:petId" element={<MedicalCardPage />} />}
            {TABS[role].map((tab) => (
              <Route
                key={tab.path}
                path={tabUrl(role, tab.path)}
                element={
                  tab.path ? (TAB_PAGES[role]?.[tab.path] ?? <PlaceholderPage title={tab.label} />) : HOME_PAGES[role]
                }
              />
            ))}
          </Route>
        </Route>
      ))}
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}
