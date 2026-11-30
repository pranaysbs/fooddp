import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';

// Pages
import LandingPage from './pages/LandingPage';
import Signup from './pages/Signup';
import Login from './pages/Login';
import ForgotPassword from './pages/ForgotPassword';
import ResetPassword from './pages/ResetPassword';
import Onboarding from './pages/Onboarding';
import Dashboard from './pages/Dashboard';
import Predictions from './pages/Predictions';
import QuickEntry from './pages/QuickEntry';
import Analytics from './pages/Analytics';
import Feedback from './pages/Feedback';
import History from './pages/History';
import Inventory from './pages/Inventory';
import POSIntegrations from './pages/POSIntegrations';
import Privacy from './pages/Privacy';
import Terms from './pages/Terms';
import Cookies from './pages/Cookies';
import Refund from './pages/Refund';
import About from './pages/About';
import Plans from './pages/Plans';
import ImportWizard from './pages/ImportWizard';
import WasteTracking from './pages/WasteTracking';
import ROIDashboard from './pages/ROIDashboard';
import PurchasingRecommendations from './pages/PurchasingRecommendations';
import Forecast from './pages/Forecast';
import KitchenPrep from './pages/KitchenPrep';
import Recipes from './pages/Recipes';
import HQDashboard from './pages/HQDashboard';
import StoreDashboard from './pages/StoreDashboard';
import Stock from './pages/Stock';
import Settings from './pages/Settings';
import AdminPayments from './pages/AdminPayments';
import { AcceptInvite, VerifyEmail } from './pages/AccountLinks';

// Components
import Navbar from './components/Navbar';
import ErrorBoundary from './components/ErrorBoundary';
import CookieBanner from './components/CookieBanner';

// Reset scroll on page change (React Router doesn't), so a tap on "Get Started"
// near the bottom of the landing page doesn't open Sign up half-way down.
function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}

function ProtectedRoute({ children, isAuthenticated, requiresOnboarding = false }) {
  const location = useLocation();
  const { loading } = useAuth();

  // Only app pages wait for the saved session to be checked; public pages render immediately.
  if (loading) {
    return (
      <div className="flex justify-center items-center min-h-screen bg-surface" aria-label="Loading">
        <div className="w-8 h-8 border-4 border-orange-200 border-t-orange-500 rounded-full animate-spin" />
      </div>
    );
  }

  if (!isAuthenticated) {
    // Remember where the user was headed so Login can send them back.
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  // If route requires onboarding and user hasn't completed it, redirect
  if (requiresOnboarding) {
    const hasCompletedOnboarding = localStorage.getItem('onboarding_completed');
    if (!hasCompletedOnboarding) {
      return <Navigate to="/onboarding" replace />;
    }
  }

  return (
    <div className="min-h-screen bg-surface">
      <Navbar />
      <main className="w-full px-2 sm:px-6 py-4 sm:py-6">
        {children}
      </main>
    </div>
  );
}

function AppRoutes() {
  const { isAuthenticated } = useAuth();

  return (
    <>
    <ScrollToTop />
    <Routes>
      {/* Public Routes */}
      <Route path="/" element={<LandingPage />} />
      <Route path="/in" element={<LandingPage market="IN" />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/login" element={<Login />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/accept-invite" element={<AcceptInvite />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route path="/about" element={<About />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route path="/terms" element={<Terms />} />
      <Route path="/cookies" element={<Cookies />} />
      <Route path="/refund" element={<Refund />} />

      {/* Protected Routes */}
      {/* Onboarding - requires auth but no onboarding check */}
      <Route
        path="/onboarding"
        element={
          isAuthenticated ? (
            <ProtectedRoute isAuthenticated={isAuthenticated} requiresOnboarding={false}>
              <Onboarding />
            </ProtectedRoute>
          ) : (
            <Navigate to="/login" />
          )
        }
      />

      {/* Protected Routes - require onboarding completion */}
      {[
        { path: '/dashboard',       element: <Dashboard /> },
        { path: '/predictions',     element: <Predictions /> },
        { path: '/quick-entry',     element: <QuickEntry /> },
        { path: '/analytics',       element: <Analytics /> },
        { path: '/feedback',        element: <Feedback /> },
        { path: '/history',         element: <History /> },
        { path: '/inventory',       element: <Inventory /> },
        { path: '/integrations',    element: <POSIntegrations /> },
        { path: '/plans',           element: <Plans /> },
        { path: '/import',          element: <ImportWizard /> },
        { path: '/waste',           element: <WasteTracking /> },
        { path: '/roi',             element: <ROIDashboard /> },
        { path: '/purchasing',      element: <PurchasingRecommendations /> },
        { path: '/forecast',        element: <Forecast /> },
        { path: '/prep',            element: <KitchenPrep /> },
        { path: '/recipes',         element: <Recipes /> },
        { path: '/hq',              element: <HQDashboard /> },
        { path: '/store',           element: <StoreDashboard /> },
        { path: '/stock',           element: <Stock /> },
        { path: '/settings',        element: <Settings /> },
        { path: '/admin/payments',  element: <AdminPayments /> },
      ].map(({ path, element }) => (
        <Route
          key={path}
          path={path}
          element={
            isAuthenticated ? (
              <ProtectedRoute isAuthenticated={isAuthenticated} requiresOnboarding={true}>
                {element}
              </ProtectedRoute>
            ) : (
              <Navigate to="/login" />
            )
          }
        />
      ))}

      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
    </>
  );
}

function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
          <CookieBanner />
        </AuthProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}

export default App;
