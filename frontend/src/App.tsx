import { useEffect, useState } from "react";
import { AnimatePresence, motion, MotionConfig, useReducedMotion } from "motion/react";
import { TopShell } from "./components/TopShell";
import { sendAction, useStreamlitPayload } from "./lib/streamlit";
import type { PageName, ThemeMode } from "./types";
import { AlgoTradingView } from "./views/AlgoTradingView";
import { DecisionEngineView } from "./views/DecisionEngineView";
import { EconometricsView } from "./views/EconometricsView";
import { HomeView } from "./views/HomeView";
import { PortfolioView } from "./views/PortfolioView";
import { ReportsView } from "./views/ReportsView";

export function App() {
  const { payload, isBusy, markBusy } = useStreamlitPayload();
  const [activePage, setActivePage] = useState<PageName>("Home");
  const [theme, setTheme] = useState<ThemeMode>("light");
  const prefersReduced = useReducedMotion();

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    if (payload?.active_page) {
      setActivePage(payload.active_page);
    }
  }, [payload?.active_page]);

  const handleToggleTheme = () => {
    document.documentElement.setAttribute("data-theme-switching", "true");
    const next: ThemeMode = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    void document.body.offsetHeight;
    requestAnimationFrame(() => {
      document.documentElement.removeAttribute("data-theme-switching");
    });
  };

  const handleAction = (action: string, data?: unknown) => {
    markBusy();
    sendAction(action, data);
  };

  if (!payload) {
    return (
      <div className="app-shell">
        <div className="app-container">
          <div className="panel" style={{ marginTop: "var(--space-lg)" }}>
            <h2>Initializing Banking and Investment Analytics</h2>
            <p style={{ marginTop: "var(--space-xs)", fontSize: "var(--text-sm)" }}>
              Connecting to quantitative models and loading live Yahoo Finance market data...
            </p>
            <div className="progress-rail" style={{ marginTop: "var(--space-md)" }}>
              <div className="progress-sweep" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="app-shell">
        <div className="app-container">
          <TopShell
            payload={payload}
            activePage={activePage}
            onSelectPage={(p) => setActivePage(p)}
            theme={theme}
            onToggleTheme={handleToggleTheme}
            isBusy={isBusy}
          />

          <main>
            <AnimatePresence mode="wait">
              <motion.div
                key={activePage}
                initial={prefersReduced ? false : { opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReduced ? undefined : { opacity: 0, y: -4 }}
                transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
              >
                {activePage === "Home" && (
                  <HomeView payload={payload} theme={theme} isBusy={isBusy} onAction={handleAction} />
                )}
                {activePage === "Portfolio Analytics" && (
                  <PortfolioView payload={payload} theme={theme} isBusy={isBusy} onAction={handleAction} />
                )}
                {activePage === "Algorithmic Trading" && (
                  <AlgoTradingView payload={payload} theme={theme} isBusy={isBusy} onAction={handleAction} />
                )}
                {activePage === "Econometrics" && (
                  <EconometricsView payload={payload} theme={theme} isBusy={isBusy} onAction={handleAction} />
                )}
                {activePage === "Investment Insights" && (
                  <DecisionEngineView payload={payload} theme={theme} />
                )}
                {activePage === "Reports" && (
                  <ReportsView payload={payload} isBusy={isBusy} onAction={handleAction} />
                )}
              </motion.div>
            </AnimatePresence>
          </main>
        </div>
      </div>
    </MotionConfig>
  );
}
