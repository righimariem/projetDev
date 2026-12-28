import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { PublicLayout, RequireRole, WorkspaceLayout } from './homey/layouts'
import { useDemo } from './homey/store'
import { Logo, ToastHost } from './homey/ui'
import HomePage from './homey/pages/Home'
import ExplorePage from './homey/pages/Explore'
import ListingDetailPage from './homey/pages/ListingDetail'
import AiSearchPage from './homey/pages/AiSearch'
import RoommatesPage from './homey/pages/Roommates'
import GroupsPage from './homey/pages/Groups'
import AiFeaturesPage from './homey/pages/AiFeatures'
import HowItWorksPage from './homey/pages/HowItWorks'
import { LoginPage, RegisterPage } from './homey/pages/Auth'
import MessagesPage from './homey/pages/Messages'
import ProfilePage from './homey/pages/Profile'
import OwnerDashboard from './homey/pages/owner/Dashboard'
import OwnerListings from './homey/pages/owner/Listings'
import AddProperty from './homey/pages/owner/AddProperty'
import OwnerRequests from './homey/pages/owner/Requests'
import OwnerNotifications from './homey/pages/owner/Notifications'
import OwnerProfile from './homey/pages/owner/Profile'
import OwnerPro from './homey/pages/owner/Pro'
import { AdminAlerts, AdminDashboard, AdminPending } from './homey/pages/admin/Admin'
import {
  AdminBoosts,
  AdminListings,
  AdminPro,
  AdminMatching,
  AdminSettings,
  AdminStatistics,
  AdminUsers,
} from './homey/pages/admin/AdminMisc'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
})

function ScrollToTop() {
  const { pathname, search } = useLocation()
  useEffect(() => {
    // Certaines pages (modales, chat) bloquent le scroll du body : on le rend
    // toujours au changement de page pour éviter une page figée.
    if (document.body.style.overflow === 'hidden') document.body.style.overflow = ''
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior })
    document.documentElement.scrollTop = 0
    document.body.scrollTop = 0
  }, [pathname, search])
  return null
}

function BootGate({ children }: { children: ReactNode }) {
  const ready = useDemo((s) => s.ready)
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    void useDemo.getState().hydrate()
    // Filet de sécurité : une API momentanément indisponible ne doit pas bloquer l'écran.
    const timer = window.setTimeout(() => {
      if (!useDemo.getState().ready) useDemo.setState({ ready: true, loading: false })
    }, 6000)
    return () => window.clearTimeout(timer)
  }, [])
  if (!ready) {
    return (
      <div className="grid min-h-screen place-items-center bg-cream">
        <div className="text-center">
          <Logo />
          <p className="mt-4 text-[11px] tracking-[0.18em] text-muted uppercase">
            Loading Homey…
          </p>
        </div>
      </div>
    )
  }
  return <>{children}</>
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BootGate>
      <BrowserRouter>
        <ScrollToTop />
        <Routes>
          {/* Auth — plein écran, sans en-tête public */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/signup" element={<RegisterPage />} />

          {/* Site public */}
          <Route element={<PublicLayout />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/properties" element={<ExplorePage />} />
            <Route path="/properties/:id" element={<ListingDetailPage />} />
            <Route path="/search/ai" element={<AiSearchPage />} />
            <Route path="/roommates" element={<RoommatesPage />} />
            <Route path="/groups" element={<GroupsPage />} />
            <Route path="/ai-features" element={<AiFeaturesPage />} />
            <Route path="/how-it-works" element={<HowItWorksPage />} />
            <Route path="/messages" element={<MessagesPage />} />
            <Route path="/messages/:id" element={<MessagesPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/preferences" element={<Navigate to="/profile?tab=preferences" replace />} />
            <Route path="/favoris" element={<Navigate to="/profile?tab=favorites" replace />} />
          </Route>

          {/* Espace propriétaire */}
          <Route
            element={
              <RequireRole role="owner">
                <WorkspaceLayout role="owner" />
              </RequireRole>
            }
          >
            <Route path="/owner" element={<OwnerDashboard />} />
            <Route path="/owner/listings" element={<OwnerListings />} />
            <Route path="/owner/listings/new" element={<AddProperty />} />
            <Route path="/owner/listings/:id/edit" element={<AddProperty />} />
            <Route path="/owner/messages" element={<MessagesPage />} />
            <Route path="/owner/messages/:id" element={<MessagesPage />} />
            <Route path="/owner/requests" element={<OwnerRequests />} />
            <Route path="/owner/notifications" element={<OwnerNotifications />} />
            <Route path="/owner/pro" element={<OwnerPro />} />
            <Route path="/owner/profile" element={<OwnerProfile />} />
          </Route>

          {/* Administration */}
          <Route
            element={
              <RequireRole role="admin">
                <WorkspaceLayout role="admin" />
              </RequireRole>
            }
          >
            <Route path="/admin" element={<AdminDashboard />} />
            <Route path="/admin/listings" element={<AdminListings />} />
            <Route path="/admin/pending" element={<AdminPending />} />
            <Route path="/admin/alerts" element={<AdminAlerts />} />
            <Route path="/admin/users" element={<AdminUsers />} />
            <Route path="/admin/owners" element={<AdminUsers role="owner" />} />
            <Route path="/admin/tenants" element={<AdminUsers role="tenant" />} />
            <Route path="/admin/matching" element={<AdminMatching />} />
            <Route path="/admin/boosts" element={<AdminBoosts />} />
            <Route path="/admin/pro" element={<AdminPro />} />
            <Route path="/admin/statistics" element={<AdminStatistics />} />
            <Route path="/admin/settings" element={<AdminSettings />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <ToastHost />
      </BrowserRouter>
      </BootGate>
    </QueryClientProvider>
  )
}
