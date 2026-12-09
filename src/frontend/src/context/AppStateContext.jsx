import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import {
  isAuthConfigured,
  loadStoredSession,
  logoutSession,
} from '../services/authAdapter.js';

const AppStateContext = createContext(null);

/**
 * Holds session & in-memory analysis state across route navigation.
 * Explicitly avoids persisting CV files, full CV text, or raw passwords in browser storage.
 */
export function AppStateProvider({ children }) {
  const [user, setUser] = useState(() => loadStoredSession());
  // With Cognito the API client fetches a fresh token itself; this is kept for older call sites.
  const [authToken, setAuthToken] = useState(null);
  const [analysesById, setAnalysesById] = useState({});
  const [activeAnalysisId, setActiveAnalysisId] = useState(null);
  const [lastJobDescription, setLastJobDescription] = useState('');

  const setSession = useCallback((nextUser, token = null) => {
    setUser(nextUser);
    setAuthToken(token);
  }, []);

  const signOut = useCallback(() => {
    logoutSession();
    setUser(null);
    setAuthToken(null);
    setAnalysesById({});
    setActiveAnalysisId(null);
    setLastJobDescription('');
  }, []);

  const saveAnalysis = useCallback((analysis, jobDescriptionText = '') => {
    if (!analysis?.analysisId) return;
    setAnalysesById((prev) => ({
      ...prev,
      [analysis.analysisId]: analysis,
    }));
    setActiveAnalysisId(analysis.analysisId);
    if (jobDescriptionText) {
      setLastJobDescription(jobDescriptionText);
    }
  }, []);

  const updateAnalysisCoverLetter = useCallback((analysisId, coverLetter) => {
    setAnalysesById((prev) => {
      const existing = prev[analysisId];
      if (!existing) return prev;
      return {
        ...prev,
        [analysisId]: {
          ...existing,
          coverLetter,
        },
      };
    });
  }, []);

  /** Merges extra fields (e.g. interview questions, plan) into a cached analysis. */
  const updateAnalysisFields = useCallback((analysisId, patch) => {
    setAnalysesById((prev) => {
      const existing = prev[analysisId];
      if (!existing) return prev;
      return { ...prev, [analysisId]: { ...existing, ...patch } };
    });
  }, []);

  const removeAnalyses = useCallback((analysisIds = null) => {
    setAnalysesById((prev) => {
      if (!analysisIds) return {};
      const next = { ...prev };
      analysisIds.forEach((id) => delete next[id]);
      return next;
    });
    setActiveAnalysisId((cur) => (!analysisIds || analysisIds.includes(cur) ? null : cur));
  }, []);

  const activeAnalysis = activeAnalysisId ? analysesById[activeAnalysisId] || null : null;
  const authConfigured = isAuthConfigured();

  const value = useMemo(
    () => ({
      user,
      authToken,
      authConfigured,
      analysesById,
      activeAnalysisId,
      activeAnalysis,
      lastJobDescription,
      setSession,
      signOut,
      saveAnalysis,
      updateAnalysisCoverLetter,
      updateAnalysisFields,
      removeAnalyses,
    }),
    [
      user,
      authToken,
      authConfigured,
      analysesById,
      activeAnalysisId,
      activeAnalysis,
      lastJobDescription,
      setSession,
      signOut,
      saveAnalysis,
      updateAnalysisCoverLetter,
      updateAnalysisFields,
      removeAnalyses,
    ]
  );

  return <AppStateContext.Provider value={value}>{children}</AppStateContext.Provider>;
}

export function useAppState() {
  const ctx = useContext(AppStateContext);
  if (!ctx) {
    throw new Error('useAppState must be used inside AppStateProvider');
  }
  return ctx;
}
