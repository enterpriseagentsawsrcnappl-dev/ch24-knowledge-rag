import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { DEFAULT_IDENTITY, DEMO_ROLES, type Identity } from './api/client';

const STORAGE_KEY = 'ch24.identity';

interface IdentityContextValue {
  identity: Identity;
  setRole: (role: string) => void;
}

const IdentityContext = createContext<IdentityContextValue | null>(null);

function loadIdentity(): Identity {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (raw) return { ...DEFAULT_IDENTITY, ...(JSON.parse(raw) as Partial<Identity>) };
  } catch {
    // sessionStorage can be unavailable; the demo identity is used instead.
  }
  return DEFAULT_IDENTITY;
}

/** Holds the demo identity. Only the role changes; the tenant and principal stay fixed for the demo. */
export function IdentityProvider({ children }: { children: ReactNode }) {
  const [identity, setIdentity] = useState<Identity>(loadIdentity);

  const value = useMemo<IdentityContextValue>(
    () => ({
      identity,
      setRole: (role: string) => {
        if (!(DEMO_ROLES as readonly string[]).includes(role)) return;
        const next = { ...identity, roles: [role] };
        setIdentity(next);
        try {
          sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        } catch {
          // Ignored: the choice still applies for this page view.
        }
      },
    }),
    [identity],
  );

  return <IdentityContext.Provider value={value}>{children}</IdentityContext.Provider>;
}

export function useIdentity(): IdentityContextValue {
  const ctx = useContext(IdentityContext);
  if (!ctx) throw new Error('useIdentity must be used inside IdentityProvider');
  return ctx;
}
