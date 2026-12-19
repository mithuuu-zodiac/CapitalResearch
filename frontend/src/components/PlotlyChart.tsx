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
      ink: "#17271F",
      muted: "#778279",
      grid: "rgba(75, 91, 81, 0.13)",
      tooltipBg: "#FFFEFA",
      tooltipBorder: "#D8DED5",
      accent: "#9B7548",
      cool: "#426A8A",
      bench: "#778279",
      ok: "#28734F",
      bad: "#A33E3A",
      series: ["#244B39", "#9B7548", "#426A8A", "#B65E4B", "#6F8F79", "#8A795F", "#758A9B", "#9A9B68"],
    };
  }
  return {
    ink: "#EDF1F4",
    muted: "#91A2AF",
    grid: "rgba(177, 195, 207, 0.12)",
    tooltipBg: "#172633",
    tooltipBorder: "#435766",
    accent: "#C7A574",
    cool: "#91B2CA",
    bench: "#AAB8C2",
    ok: "#83C4A1",
    bad: "#E19A90",
    series: ["#91B99F", "#C7A574", "#91B2CA", "#E19A90", "#A78BFA", "#70BDB0", "#AAB8C2", "#D9B66F"],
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
        title: xTitle ? { text: xTitle, standoff: 10, font: { family: "Inter, sans-serif", color: pal.ink, size: 12 } } : undefined,
        gridcolor: pal.grid,
        gridwidth: 1,
        zeroline: false,
        automargin: true,
        tickfont: { family: "JetBrains Mono, monospace", size: 10, color: pal.muted },
      };

      const baseYaxis = {
        title: yTitle ? { text: yTitle, standoff: 8, font: { family: "Inter, sans-serif", color: pal.ink, size: 12 } } : undefined,
        gridcolor: pal.grid,
        gridwidth: 1,
        zerolinecolor: pal.grid,
        automargin: true,
        tickfont: { family: "JetBrains Mono, monospace", size: 10, color: pal.muted },
      };

      const mergedLayout: Partial<Layout> = {
        title: title
          ? {
              text: title,
              font: { family: "Inter, sans-serif", size: 14, color: pal.ink },
              x: 0,
              xanchor: "left",
              y: 0.96,
            }
          : undefined,
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: { family: "Inter, sans-serif", size: 12, color: pal.muted },
        hoverlabel: {
          bgcolor: pal.tooltipBg,
          bordercolor: pal.tooltipBorder,
          font: { family: "Inter, sans-serif", size: 12, color: pal.ink },
          namelength: -1,
        },
        height,
        margin: { l: 58, r: 24, t: title ? 48 : 24, b: showLegend ? (xTitle ? 108 : 88) : 52 },
        hovermode: "x unified",
        showlegend: showLegend,
        legend: {
          orientation: "h",
          yanchor: "top",
          y: xTitle ? -0.36 : -0.24,
          xanchor: "left",
          x: 0,
          font: { family: "Inter, sans-serif", size: 11, color: pal.ink },
          bgcolor: "rgba(0,0,0,0)",
          itemclick: "toggle",
          itemdoubleclick: "toggleothers",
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
      if (el.offsetWidth > 0 && plotly) plotly.Plots.resize(el);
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
