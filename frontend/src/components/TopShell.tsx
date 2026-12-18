import { Activity, BarChart3, CheckCircle2, FileSpreadsheet, Home, LineChart, Moon, Sun } from "lucide-react";
import { motion } from "motion/react";
import type { ReactNode } from "react";
import { formatBenchmarkName } from "../lib/formatters";
import type { AppPayload, PageName, ThemeMode } from "../types";
import { BrandLogo } from "./BrandLogo";

const NAV_ITEMS: Array<{ name: PageName; label: string; icon: ReactNode }> = [
  { name: "Home", label: "Overview", icon: <Home size={15} /> },
  { name: "Portfolio Analytics", label: "Portfolio", icon: <BarChart3 size={15} /> },
  { name: "Algorithmic Trading", label: "Trading", icon: <LineChart size={15} /> },
  { name: "Econometrics", label: "Econometrics", icon: <Activity size={15} /> },
  { name: "Investment Insights", label: "Decisions", icon: <CheckCircle2 size={15} /> },
  { name: "Reports", label: "Reports", icon: <FileSpreadsheet size={15} /> },
];

interface TopShellProps {
  payload: AppPayload;
  activePage: PageName;
  onSelectPage: (page: PageName) => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  isBusy: boolean;
}

export function TopShell({
  payload,
  activePage,
  onSelectPage,
  theme,
  onToggleTheme,
  isBusy,
}: TopShellProps) {
  const { config, home } = payload;
  const cleanBench = formatBenchmarkName(home.benchmark_ticker, home.benchmark_name);

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <BrandLogo compact />

        <nav className="nav-tabs" role="tablist" aria-label="Primary modules">
          {NAV_ITEMS.map(({ name, label, icon }) => {
            const isActive = name === activePage;
            return (
              <button
                key={name}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`nav-tab ${isActive ? "nav-tab--active" : ""}`}
                onClick={() => onSelectPage(name)}
              >
                {isActive && (
                  <motion.span
                    layoutId="primary-nav-indicator"
                    className="nav-tab-indicator"
                    transition={{ type: "spring", stiffness: 460, damping: 36 }}
                  />
                )}
                <span className="nav-tab-label">
                  {icon}
                  <span>{label}</span>
                </span>
              </button>
            );
          })}
        </nav>

        <div className="topbar-actions">
          <div className="status-summary" title={`Benchmark: ${cleanBench}`}>
            <span>{cleanBench}</span>
            <span className="status-sep" aria-hidden="true" />
            <span>{home.valid_tickers.length} Assets</span>
            <span className="status-sep" aria-hidden="true" />
            <span>
              {config.horizon_years}Y {config.risk_appetite}
            </span>
          </div>

          <button
            type="button"
            className="btn btn--ghost"
            onClick={onToggleTheme}
            aria-label={theme === "dark" ? "Switch to Alabaster Light theme" : "Switch to Obsidian Dark theme"}
          >
            {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            <span className="theme-label">{theme === "dark" ? "Light" : "Dark"}</span>
          </button>
        </div>
      </div>

      {isBusy && (
        <div className="progress-rail" role="status" aria-label="Running quantitative model update">
          <div className="progress-sweep" />
        </div>
      )}
    </header>
  );
}
