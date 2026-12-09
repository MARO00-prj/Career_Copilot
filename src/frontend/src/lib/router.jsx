import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

const RouterContext = createContext(null);

function normalizePathname(rawPath) {
  if (!rawPath) return '/';
  const cleaned = rawPath.split('?')[0].split('#')[0];
  if (cleaned.length > 1 && cleaned.endsWith('/')) {
    return cleaned.slice(0, -1);
  }
  return cleaned;
}

export function RouterProvider({ children }) {
  const [pathname, setPathname] = useState(() => normalizePathname(window.location.pathname));

  useEffect(() => {
    const handlePopState = () => {
      setPathname(normalizePathname(window.location.pathname));
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const navigate = useCallback((to, options = {}) => {
    const [rawPath, rawSearch] = (to || '/').split('?');
    const targetPath = normalizePathname(rawPath);
    const fullTarget = rawSearch ? `${targetPath}?${rawSearch}` : targetPath;
    if (options.replace) {
      window.history.replaceState({}, '', fullTarget);
    } else if (fullTarget !== `${window.location.pathname}${window.location.search}`) {
      window.history.pushState({}, '', fullTarget);
    }
    setPathname(targetPath);
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, []);

  const value = useMemo(() => ({ pathname, navigate }), [pathname, navigate]);
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

export function useRouter() {
  const ctx = useContext(RouterContext);
  if (!ctx) {
    throw new Error('useRouter must be used inside RouterProvider');
  }
  return ctx;
}

export function Link({ to, onClick, children, ...props }) {
  const { navigate } = useRouter();

  const handleClick = (e) => {
    if (onClick) onClick(e);
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) {
      return;
    }
    e.preventDefault();
    navigate(to);
  };

  return (
    <a href={to} onClick={handleClick} {...props}>
      {children}
    </a>
  );
}

/**
 * Matches current pathname against application routes.
 * @param {string} pathname
 */
export function matchAppRoute(pathname) {
  if (pathname === '/') return { route: 'landing', params: {} };
  if (pathname === '/analyze') return { route: 'analyze', params: {} };
  if (pathname === '/settings') return { route: 'settings', params: {} };
  if (pathname === '/login') return { route: 'login', params: {} };
  if (pathname === '/register') return { route: 'register', params: {} };
  if (pathname === '/history') return { route: 'history', params: {} };
  if (pathname === '/account') return { route: 'account', params: {} };
  if (pathname === '/results') return { route: 'results', params: { id: null } };
  if (pathname.startsWith('/results/')) {
    const id = decodeURIComponent(pathname.slice('/results/'.length));
    return id ? { route: 'results', params: { id } } : { route: 'not-found', params: {} };
  }
  if (pathname === '/prepare') return { route: 'prepare', params: { id: null } };
  if (pathname.startsWith('/prepare/')) {
    const id = decodeURIComponent(pathname.slice('/prepare/'.length));
    return id ? { route: 'prepare', params: { id } } : { route: 'not-found', params: {} };
  }
  return { route: 'not-found', params: {} };
}
