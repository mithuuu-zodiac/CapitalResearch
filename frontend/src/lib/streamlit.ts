import { useEffect, useState } from "react";
import type { AppPayload } from "../types";

interface StreamlitRenderEvent {
  type: string;
  args?: {
    payload?: AppPayload;
  };
}

export function postToStreamlit(type: string, data?: Record<string, unknown>): void {
  window.parent.postMessage(
    {
      isStreamlitMessage: true,
      type,
      ...data,
    },
    "*"
  );
}

export function sendAction(action: string, payload?: unknown): void {
  postToStreamlit("streamlit:setComponentValue", {
    value: {
      action,
      payload: payload ?? {},
      reqId: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    },
    dataType: "json",
  });
}

function getDocumentHeight(): number {
  const root = document.documentElement;
  const body = document.body;
  const appRoot = document.getElementById("root");
  return Math.ceil(
    Math.max(
      root?.scrollHeight ?? 0,
      root?.offsetHeight ?? 0,
      body?.scrollHeight ?? 0,
      body?.offsetHeight ?? 0,
      appRoot?.scrollHeight ?? 0,
      appRoot?.offsetHeight ?? 0
    )
  );
}

export function useStreamlitPayload(): { payload: AppPayload | null; isBusy: boolean; clearBusy: () => void; markBusy: () => void } {
  const [payload, setPayload] = useState<AppPayload | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    let frameId = 0;
    let lastHeight = 0;

    const reportHeight = () => {
      // Coalesce multiple layout changes into one message per animation frame.
      cancelAnimationFrame(frameId);
      frameId = requestAnimationFrame(() => {
        const height = Math.max(320, getDocumentHeight());
        if (Math.abs(height - lastHeight) > 1) {
          lastHeight = height;
          postToStreamlit("streamlit:setFrameHeight", { height });
        }
      });
    };

    const onMessage = (event: MessageEvent<StreamlitRenderEvent>) => {
      if (!event.data || event.data.type !== "streamlit:render") return;
      if (event.data.args?.payload) {
        setPayload(event.data.args.payload);
        setIsBusy(false);
      }
    };

    window.addEventListener("message", onMessage);
    window.addEventListener("resize", reportHeight);
    postToStreamlit("streamlit:componentReady", { apiVersion: 1 });

    // Observe both the app root and document: charts, tabs, fonts and async content
    // can all change the component height without a browser-window resize.
    const observed = [document.documentElement, document.body, document.getElementById("root")].filter(
      (node): node is Element => node instanceof Element
    );
    const resizeObserver = typeof ResizeObserver !== "undefined"
      ? new ResizeObserver(reportHeight)
      : null;
    observed.forEach((node) => resizeObserver?.observe(node));

    // MutationObserver covers DOM updates that do not change an observed box immediately.
    const mutationObserver = typeof MutationObserver !== "undefined"
      ? new MutationObserver(reportHeight)
      : null;
    if (document.getElementById("root")) {
      mutationObserver?.observe(document.getElementById("root")!, {
        childList: true,
        subtree: true,
        attributes: true,
      });
    }

    // Fonts and Plotly can finish layout after the first React paint.
    if (document.fonts?.ready) {
      void document.fonts.ready.then(reportHeight);
    }
    reportHeight();

    return () => {
      cancelAnimationFrame(frameId);
      resizeObserver?.disconnect();
      mutationObserver?.disconnect();
      window.removeEventListener("message", onMessage);
      window.removeEventListener("resize", reportHeight);
    };
  }, []);

  return {
    payload,
    isBusy,
    clearBusy: () => setIsBusy(false),
    markBusy: () => setIsBusy(true),
  };
}
