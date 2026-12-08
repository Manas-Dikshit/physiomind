"use client";

import { useEffect, useReducer, useState } from "react";

import { API_BASE } from "@/lib/api/client";
import type { StageEvent } from "@/lib/api/types";
import { MOCK_MODE } from "@/lib/env";
import { initialStages, isFinished, reduceStageEvent, STAGE_ORDER, type StageState } from "./stages";

type Action =
  | { type: "event"; event: StageEvent }
  | { type: "reset" };

function reducer(state: StageState[], action: Action): StageState[] {
  if (action.type === "reset") return initialStages();
  return reduceStageEvent(state, action.event);
}

/**
 * Live stage timeline from SSE. EventSource reconnects on its own and replays
 * with Last-Event-ID, so no client-side retry loop is needed.
 * TODO(api): add polling fallback once GET /analyses/{id} exposes a status field.
 */
export function useAnalysisEvents(analysisId: string, enabled: boolean) {
  const [stages, dispatch] = useReducer(reducer, undefined, initialStages);
  const [connected, setConnected] = useState(false);
  const [transportError, setTransportError] = useState(false);

  useEffect(() => {
    if (!enabled) return;
    if (MOCK_MODE) {
      const timers: ReturnType<typeof setTimeout>[] = [];
      let elapsed = 0;
      STAGE_ORDER.forEach((stage, i) => {
        const start = elapsed;
        timers.push(
          setTimeout(() => {
            dispatch({
              type: "event",
              event: { stage, status: "started", at: new Date().toISOString() },
            });
            setConnected(true);
          }, start),
        );
        const doneAt = start + 260 + i * 40;
        timers.push(
          setTimeout(() => {
            dispatch({
              type: "event",
              event: {
                stage,
                status: "done",
                at: new Date().toISOString(),
                duration_ms: 260 + i * 40,
              },
            });
          }, doneAt),
        );
        elapsed = doneAt + 90;
      });
      return () => timers.forEach(clearTimeout);
    }

    const source = new EventSource(
      `${API_BASE}/analyses/${encodeURIComponent(analysisId)}/events`,
    );
    const seen = new Set<string>();
    source.onopen = () => {
      setConnected(true);
      setTransportError(false);
    };
    source.onmessage = (message) => {
      try {
        const event = JSON.parse(message.data) as StageEvent;
        if (!event || !event.stage) return;
        dispatch({ type: "event", event });
        if (event.status === "done") seen.add(event.stage);
        if (event.status === "error" || seen.size >= STAGE_ORDER.length) {
          source.close();
          setConnected(false);
        }
      } catch {
        /* ignore malformed frame; the stream stays open */
      }
    };
    const finish = () => {
      source.close();
      setConnected(false);
    };
    source.addEventListener("done", finish);
    source.addEventListener("failed", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data) as { detail?: string };
        dispatch({
          type: "event",
          event: {
            stage: "report",
            status: "error",
            at: new Date().toISOString(),
            detail: data.detail ?? "Analysis failed.",
          },
        });
      } catch {
        /* ignore */
      }
      finish();
    });
    source.onerror = () => {
      setConnected(false);
      setTransportError(true);
    };
    return () => source.close();
  }, [analysisId, enabled]);

  const finished = isFinished(stages);
  return { stages, connected, transportError, finished, mocked: MOCK_MODE };
}
