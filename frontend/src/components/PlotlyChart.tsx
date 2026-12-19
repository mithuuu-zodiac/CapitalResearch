import { useEffect, useRef } from "react";
import type { Config, Data, Layout } from "plotly.js-dist-min";

let plotlyPromise: Promise<typeof import("plotly.js-dist-min").default> | null = null;
const loadPlotly = () => {
  if (!plotlyPromise) plotlyPromise = import("plotly.js-dist-min").then((module) => module.default);
  return plotlyPromise;
};
import type { ThemeMode } from "../types";

export function getConsoleThemeColors(theme: ThemeMode) {
  if (theme === "light") {
    return {
      ink: "#1E1D1B",
      muted: "#6B6760",
      grid: "rgba(120, 113, 108, 0.14)",
      tooltipBg: "#FFFFFF",
      tooltipBorder: "#D6D3CD",
      accent: "#9B7443",
      cool: "#2563EB",
      bench: "#475569",
      ok: "#15803D",
      bad: "#B91C1C",
      series: ["#245B45", "#A77B42", "#6F8F79", "#B65E4B", "#4D7182", "#8A795F", "#758A9B", "#9A9B68"],
    };
  }
  return {
    ink: "#F1F5F9",
    muted: "#94A3B8",
    grid: "rgba(148, 163, 184, 0.10)",
    tooltipBg: "#151921",
    tooltipBorder: "#2A313E",
    accent: "#E6A83A",
    cool: "#5DA5E8",
    bench: "#CBD5E1",
    ok: "#4CC38A",
    bad: "#E06C65",
    series: ["#5DA5E8", "#E6A83A", "#4CC38A", "#E06C65", "#A78BFA", "#2DD4BF", "#94A3B8", "#F59E0B"],
  };
}

interface PlotlyChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  theme: ThemeMode;
  height?: number;
  title?: string;
  xTitle?: string;
  yTitle?: string;
  showLegend?: boolean;
}

export function PlotlyChart({
  data,
  layout,
  theme,
  height = 380,
  title = "",
  xTitle = "",
  yTitle = "",
  showLegend = true,
}: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const pal = getConsoleThemeColors(theme);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    let cancelled = false;
    let plotly: Awaited<ReturnType<typeof loadPlotly>> | null = null;

    const render = async () => {
      plotly = await loadPlotly();
      if (cancelled || !containerRef.current) return;

    const baseXaxis = {
      title: xTitle ? { text: xTitle, standoff: 10, font: { family: "Plus Jakarta Sans, sans-serif", color: pal.ink, size: 12 } } : undefined,
      gridcolor: pal.grid,
      gridwidth: 1,
      zeroline: false,
      automargin: true,
      tickfont: { family: "IBM Plex Mono, Plus Jakarta Sans, monospace", size: 11, color: pal.muted },
    };

    const baseYaxis = {
      title: yTitle ? { text: yTitle, standoff: 8, font: { family: "Plus Jakarta Sans, sans-serif", color: pal.ink, size: 12 } } : undefined,
      gridcolor: pal.grid,
      gridwidth: 1,
      zerolinecolor: pal.grid,
      automargin: true,
      tickfont: { family: "IBM Plex Mono, Plus Jakarta Sans, monospace", size: 11, color: pal.muted },
    };

    const mergedLayout: Partial<Layout> = {
      title: title
        ? {
            text: title,
            font: { family: "Plus Jakarta Sans, sans-serif", size: 14, color: pal.ink },
            x: 0,
            xanchor: "left",
            y: 0.96,
          }
        : undefined,
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "Plus Jakarta Sans, sans-serif", size: 12, color: pal.muted },
      hoverlabel: {
        bgcolor: pal.tooltipBg,
        bordercolor: pal.tooltipBorder,
        font: { family: "Plus Jakarta Sans, sans-serif", size: 12, color: pal.ink },
      },
      height,
      margin: { l: 54, r: 22, t: title ? 46 : 22, b: showLegend ? (xTitle ? 104 : 84) : 48 },
      hovermode: "x unified",
      showlegend: showLegend,
      legend: {
        orientation: "h",
        yanchor: "top",
        y: xTitle ? -0.34 : -0.22,
        xanchor: "left",
        x: 0,
        font: { family: "Plus Jakarta Sans, sans-serif", size: 11, color: pal.ink },
      },
      ...layout,
      xaxis: { ...baseXaxis, ...(layout?.xaxis as Record<string, unknown> | undefined) },
      yaxis: { ...baseYaxis, ...(layout?.yaxis as Record<string, unknown> | undefined) },
    };

    const config: Partial<Config> = {
      displayModeBar: "hover",
      displaylogo: false,
      responsive: true,
      modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
    };

    await plotly.react(el, data, mergedLayout, config);
    };

    void render();

    const observer = new ResizeObserver(() => {
      if (el.offsetWidth > 0) {
        if (plotly) plotly.Plots.resize(el);
      }
    });
    observer.observe(el);

    return () => {
      cancelled = true;
      observer.disconnect();
      if (plotly) plotly.purge(el);
    };
  }, [data, layout, theme, height, title, xTitle, yTitle, showLegend, pal.grid, pal.ink, pal.muted, pal.tooltipBg, pal.tooltipBorder]);

  return <div ref={containerRef} className="chart-host" style={{ minHeight: height }} />;
}
