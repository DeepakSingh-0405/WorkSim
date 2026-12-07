"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  askSessionAssistant,
  getSessionColleagues,
  getSessionDetail,
  streamSessionAssistant,
} from "./api";

function makeClientMessageId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export function useColleagueAssistant({
  accessToken,
  sessionId,
  channelName,
  isReadOnly,
  setSession,
  saveBeforeAsk,
  setErrorBanner,
  setStatusBanner,
}) {
  const [colleagues, setColleagues] = useState([]);
  const [isAskingAssistant, setIsAskingAssistant] = useState(false);
  const [streamingReply, setStreamingReply] = useState(null);
  const [pendingUserMessage, setPendingUserMessage] = useState(null);
  const abortControllerRef = useRef(null);

  useEffect(() => {
    if (!accessToken || !sessionId) return undefined;
    const controller = new AbortController();

    getSessionColleagues(accessToken, sessionId, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted && Array.isArray(data?.colleagues)) {
          setColleagues(data.colleagues);
        }
      })
      .catch(() => {
        // Channel stays usable even if optional colleague chips fail to pre-fetch.
      });

    return () => {
      controller.abort();
      abortControllerRef.current?.abort();
    };
  }, [accessToken, sessionId]);

  const askAssistant = useCallback(
    async (text) => {
      const cleaned = (text || "").trim();
      if (!cleaned || isAskingAssistant || isReadOnly || !accessToken || !sessionId) return;

      const controller = new AbortController();
      abortControllerRef.current = controller;
      const clientMessageId = makeClientMessageId();

      setIsAskingAssistant(true);
      setErrorBanner("");
      setStatusBanner("");
      setPendingUserMessage({
        id: `pending-${clientMessageId}`,
        sender: "You",
        role: "candidate",
        text: cleaned,
        timestamp: new Date().toISOString(),
      });
      setStreamingReply({
        id: `stream-${clientMessageId}`,
        sender: "AI Colleague",
        handle: "",
        role: "",
        routingMode: "default",
        text: "",
      });

      try {
        if (saveBeforeAsk) {
          await saveBeforeAsk();
        }

        let completed = null;
        try {
          completed = await streamSessionAssistant(accessToken, sessionId, cleaned, {
            clientMessageId,
            signal: controller.signal,
            onMeta: (meta) => {
              setStreamingReply((prev) => ({
                id: prev?.id || `stream-${clientMessageId}`,
                sender: meta?.sender || prev?.sender || "AI Colleague",
                handle: meta?.agent_handle || prev?.handle || "",
                role: meta?.role || prev?.role || "",
                routingMode: meta?.routing_mode || "default",
                text: prev?.text || "",
              }));
            },
            onDelta: (deltaText) => {
              if (!deltaText) return;
              setStreamingReply((prev) => ({
                id: prev?.id || `stream-${clientMessageId}`,
                sender: prev?.sender || "AI Colleague",
                handle: prev?.handle || "",
                role: prev?.role || "",
                routingMode: prev?.routingMode || "default",
                text: `${prev?.text || ""}${deltaText}`,
              }));
            },
          });
        } catch (streamErr) {
          if (streamErr?.name === "AbortError") throw streamErr;

          // If SSE dropped after server persisted, recover exact session without duplicating.
          if (streamErr?.code === "STREAM_INCOMPLETE" || streamErr?.code === "NETWORK_ERROR") {
            const refreshed = await getSessionDetail(accessToken, sessionId, {
              signal: controller.signal,
            }).catch(() => null);
            const alreadyPersisted = refreshed?.current_state?.messages?.some(
              (m) => m?.reply_to_client_message_id === clientMessageId,
            );
            if (alreadyPersisted && refreshed) {
              completed = { session: refreshed, message: refreshed.current_state.messages.at(-1) };
            } else {
              const fallbackSession = await askSessionAssistant(accessToken, sessionId, cleaned, {
                clientMessageId,
                signal: controller.signal,
              });
              completed = {
                session: fallbackSession,
                message: fallbackSession?.current_state?.messages?.at(-1),
              };
            }
          } else {
            throw streamErr;
          }
        }

        if (completed?.session) {
          setSession(completed.session);
          const responder = completed.message?.sender || "AI colleague";
          const handleSuffix = completed.message?.agent_handle
            ? ` (@${completed.message.agent_handle})`
            : "";
          setStatusBanner(`${responder}${handleSuffix} replied in ${channelName} (advisory only).`);
        }
      } catch (err) {
        if (err?.name !== "AbortError") {
          setErrorBanner(err?.message || "Failed to reach AI colleague.");
        }
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
        setPendingUserMessage(null);
        setStreamingReply(null);
        setIsAskingAssistant(false);
      }
    },
    [
      accessToken,
      channelName,
      isAskingAssistant,
      isReadOnly,
      saveBeforeAsk,
      sessionId,
      setErrorBanner,
      setSession,
      setStatusBanner,
    ],
  );

  return {
    colleagues,
    isAskingAssistant,
    streamingReply,
    pendingUserMessage,
    askAssistant,
  };
}
