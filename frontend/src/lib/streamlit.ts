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

export function useStreamlitPayload(): { payload: AppPayload | null; isBusy: boolean; clearBusy: () => void; markBusy: () => void } {
  const [payload, setPayload] = useState<AppPayload | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    const onMessage = (event: MessageEvent<StreamlitRenderEvent>) => {
      if (!event.data || event.data.type !== "streamlit:render") return;
      if (event.data.args?.payload) {
        setPayload(event.data.args.payload);
        setIsBusy(false);
      }
    };

    window.addEventListener("message", onMessage);
    postToStreamlit("streamlit:componentReady", { apiVersion: 1 });
    postToStreamlit("streamlit:setFrameHeight", { height: window.innerHeight || 900 });

    const onResize = () => {
      postToStreamlit("streamlit:setFrameHeight", { height: window.innerHeight || 900 });
    };
    window.addEventListener("resize", onResize);

    return () => {
      window.removeEventListener("message", onMessage);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  return {
    payload,
    isBusy,
    clearBusy: () => setIsBusy(false),
    markBusy: () => setIsBusy(true),
  };
}
