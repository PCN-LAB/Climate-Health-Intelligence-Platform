import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

/**
 * CHIP design-personality theme: "carbon" (IBM Carbon-flavoured — sharp
 * 2px corners, flat surfaces, minimal shadow, dense 8px grid) vs "fluent"
 * (Fluent 2-flavoured — 8px+ corners, layered elevation, more generous
 * whitespace, softer motion). Both read the SAME semantic tokens from
 * src/styles/tokens.css, so this only ever flips a `data-theme` attribute
 * on <html> — no component needs to know which theme is active.
 *
 * This is independent of Carbon's own light/dark <Theme theme="white"|
 * "g100"> toggle in App.tsx, which keeps controlling Carbon components
 * during the migration. Two switches, two different axes: this one is
 * "which design language", that one is "light vs dark".
 */
export type DesignTheme = 'carbon' | 'fluent';

const STORAGE_KEY = 'chip.designTheme';
const ATTR = 'data-theme';

interface ThemeContextValue {
  theme: DesignTheme;
  setTheme: (t: DesignTheme) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readInitialTheme(): DesignTheme {
  if (typeof window === 'undefined') return 'carbon';
  const saved = window.localStorage.getItem(STORAGE_KEY);
  return saved === 'fluent' ? 'fluent' : 'carbon';
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<DesignTheme>(readInitialTheme);

  useEffect(() => {
    document.documentElement.setAttribute(ATTR, theme);
    window.localStorage.setItem(STORAGE_KEY, theme);
  }, [theme]);

  const setTheme = useCallback((t: DesignTheme) => setThemeState(t), []);
  const toggleTheme = useCallback(
    () => setThemeState((t) => (t === 'carbon' ? 'fluent' : 'carbon')),
    [],
  );

  const value = useMemo(() => ({ theme, setTheme, toggleTheme }), [theme, setTheme, toggleTheme]);

  return (
    <ThemeContext.Provider value={value}>
      <div data-chip-root style={{ minHeight: '100%' }}>
        {children}
      </div>
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme() must be used within <ThemeProvider>');
  }
  return ctx;
}
