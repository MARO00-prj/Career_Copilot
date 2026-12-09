import { RouterProvider, matchAppRoute, useRouter } from './lib/router.jsx';
import { AppStateProvider, useAppState } from './context/AppStateContext.jsx';
import { AppShell } from './components/layout/AppShell.jsx';
import { AuthLayout } from './components/layout/AuthLayout.jsx';
import { LoginPage } from './pages/LoginPage.jsx';
import { RegisterPage } from './pages/RegisterPage.jsx';
import { AccountPage } from './pages/AccountPage.jsx';
import { NewAnalysisPage } from './pages/NewAnalysisPage.jsx';
import { ResultsPage } from './pages/ResultsPage.jsx';
import { PreparationPage } from './pages/PreparationPage.jsx';
import { HistoryPage } from './pages/HistoryPage.jsx';
import { NotFoundPage } from './pages/NotFoundPage.jsx';
import { LandingPage } from './pages/LandingPage.jsx';
import { SettingsPage } from './pages/SettingsPage.jsx';

function AppRoutes() {
  const { pathname } = useRouter();
  const { authConfigured, user } = useAppState();
  const { route, params } = matchAppRoute(pathname);

  // Only enforce route protection when a real auth provider is configured
  const requiresAuth =
    authConfigured &&
    !user &&
    ['analyze', 'results', 'prepare', 'history', 'account', 'settings'].includes(route);

  const effectiveRoute = requiresAuth ? 'login' : route;

  let pageContent;
  switch (effectiveRoute) {
    case 'login':
      pageContent = <LoginPage />;
      break;
    case 'register':
      pageContent = <RegisterPage />;
      break;
    case 'settings':
      pageContent = <SettingsPage />;
      break;
    case 'account':
      pageContent = <AccountPage />;
      break;
    case 'analyze':
      pageContent = <NewAnalysisPage />;
      break;
    case 'results':
      pageContent = <ResultsPage routeId={params.id} />;
      break;
    case 'prepare':
      pageContent = <PreparationPage routeId={params.id} />;
      break;
    case 'history':
      pageContent = <HistoryPage />;
      break;
    default:
      pageContent = <NotFoundPage />;
  }

  if (effectiveRoute === 'landing') return <LandingPage />;
  if (effectiveRoute === 'login' || effectiveRoute === 'register') {
    return <AuthLayout>{pageContent}</AuthLayout>;
  }
  return <AppShell activeRoute={effectiveRoute}>{pageContent}</AppShell>;
}

export default function App() {
  return (
    <RouterProvider>
      <AppStateProvider>
        <AppRoutes />
      </AppStateProvider>
    </RouterProvider>
  );
}
