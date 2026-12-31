import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import type { Role } from './api/auth'
import { AppLayout } from './components/AppLayout'
import { TABS, tabUrl } from './components/navigation'
import { CABINET } from './components/next'
import { ProtectedRoute } from './components/ProtectedRoute'
import LandingPage from './pages/landing/LandingPage'
import PrivacyPage from './pages/landing/PrivacyPage'
import PlaceholderPage from './pages/PlaceholderPage'
import AppointmentsPage from './pages/owner/AppointmentsPage'
import PetsPage from './pages/owner/PetsPage'
import BookingPage from './pages/owner/BookingPage'
import PetPage from './pages/owner/PetPage'
import VisitPrintPage from './pages/owner/VisitPrintPage'
import ProfilePage from './pages/ProfilePage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import RemindersPage from './pages/owner/RemindersPage'
import AdminAppointmentsPage from './pages/admin/AdminAppointmentsPage'
import AnalyticsPage from './pages/admin/AnalyticsPage'
import ReportPrintPage from './pages/admin/ReportPrintPage'
import SchedulePage from './pages/admin/SchedulePage'
import CatalogsPage from './pages/admin/CatalogsPage'
import ServicesPage from './pages/admin/ServicesPage'
import UsersPage from './pages/admin/UsersPage'
import OwnerDashboard from './pages/owner/OwnerDashboard'
import MedicalCardPage from './pages/vet/MedicalCardPage'
import RecordsPage from './pages/vet/RecordsPage'
import VetDashboard from './pages/vet/VetDashboard'
import NewPlanPage from './pages/vet/NewPlanPage'
import PatientsPage from './pages/vet/PatientsPage'
import PlanPage from './pages/vet/PlanPage'
import PlansPage from './pages/vet/PlansPage'

/** Головні вкладки (шлях ''); у адміністратора її немає — `/admin` веде в «Аналітику» */
const HOME_PAGES: Partial<Record<Role, React.ReactNode>> = {
  OWNER: <OwnerDashboard />,
  VET: <VetDashboard />,
}

/** Готові вкладки, крім головної; решта — заглушки */
const TAB_PAGES: Partial<Record<Role, Record<string, React.ReactNode>>> = {
  OWNER: { pets: <PetsPage />, appointments: <AppointmentsPage />, reminders: <RemindersPage /> },
  VET: { patients: <PatientsPage />, records: <RecordsPage />, plans: <PlansPage /> },
  ADMIN: { users: <UsersPage />, services: <ServicesPage />, catalogs: <CatalogsPage />, appointments: <AdminAppointmentsPage />, schedule: <SchedulePage />, analytics: <AnalyticsPage /> },
}

/** Перенаправлення зі збереженням параметрів (`/admin/reports?from=…&to=…` → «Аналітика» з тим самим періодом) */
function Redirect({ to }: { to: string }) {
  return <Navigate to={to + useLocation().search} replace />
}

/** Окремої сторінки входу немає: `/login?…` веде в блок входу на лендингу з тими самими параметрами */
function LoginRedirect() {
  return <Navigate to={CABINET + useLocation().search} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/privacy" element={<PrivacyPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/login" element={<LoginRedirect />} />
      {(Object.keys(TABS) as Role[]).map((role) => (
        <Route key={role} element={<ProtectedRoute role={role} />}>
          {/* друкований звіт — без шапки й вкладок кабінету */}
          {role === 'ADMIN' && <Route path="/admin/reports/print" element={<ReportPrintPage />} />}
          {/* колишня вкладка «Препарати» тепер у «Довідниках» */}
          {role === 'ADMIN' && <Route path="/admin/drugs" element={<Navigate to="/admin/catalogs" replace />} />}
          {/* «Дашборд» і «Звіти» об'єднано в «Аналітику» */}
          {role === 'ADMIN' && <Route path="/admin" element={<Redirect to="/admin/analytics" />} />}
          {role === 'ADMIN' && <Route path="/admin/reports" element={<Redirect to="/admin/analytics" />} />}
          {role === 'OWNER' && <Route path="/owner/visits/:recordId/print" element={<VisitPrintPage />} />}
          <Route element={<AppLayout />}>
            <Route path={tabUrl(role, 'profile')} element={<ProfilePage />} />
            {role === 'OWNER' && (
              <>
                <Route path="/owner/pets/:petId" element={<PetPage />} />
                <Route path="/owner/appointments/new" element={<BookingPage />} />
              </>
            )}
            {role === 'VET' && (
              <>
                <Route path="/vet/records/:petId" element={<MedicalCardPage />} />
                <Route path="/vet/plans/new" element={<NewPlanPage />} />
                <Route path="/vet/plans/:planId" element={<PlanPage />} />
              </>
            )}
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
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
