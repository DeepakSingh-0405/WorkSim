"use client";

import { useEffect, useRef, useState } from "react";

export function SweSlackPanel({
  channelName = "#incident-checkout",
  messages,
  colleagues = [],
  streamingReply = null,
  pendingUserMessage = null,
  onSendMessage,
  onAskAssistant,
  isSending,
  isAskingAssistant,
  isReadOnly,
}) {
  const [draftMessage, setDraftMessage] = useState("");
  const inputRef = useRef(null);
  const listRef = useRef(null);
  const isBusy = isSending || isAskingAssistant;

  useEffect(() => {
    const el = listRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages.length, pendingUserMessage?.id, streamingReply?.text]);

  async function handleSubmit(event) {
    event.preventDefault();
    const text = draftMessage.trim();
    if (!text || isBusy || isReadOnly) return;
    setDraftMessage("");
    await onSendMessage(text);
  }

  async function handleAskColleague() {
    const text = draftMessage.trim();
    if (!text || isBusy || isReadOnly || !onAskAssistant) return;
    setDraftMessage("");
    await onAskAssistant(text);
  }

  function handleSelectMention(handle) {
    if (isReadOnly || isBusy) return;
    const cleaned = draftMessage.replace(/^@[A-Za-z0-9_-]+\s*/, "").trimStart();
    setDraftMessage(`@${handle} ${cleaned}`);
    inputRef.current?.focus();
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (event.isComposing || event.keyCode === 229) {
        return;
      }
      event.currentTarget.form?.requestSubmit();
    }
  }

  return (
    <div className="flex flex-col rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div className="border-b border-[var(--surface-border)] px-4 py-3">
        <h2 className="text-sm font-semibold text-[var(--text-primary)]">{channelName}</h2>
        <p className="text-xs text-[var(--text-muted)]">
          Team channel · @mention an AI colleague for bounded advice or post a team update
        </p>
        {colleagues.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5" aria-label="AI colleague mentions">
            {colleagues.map((colleague) => (
              <button
                key={colleague.handle}
                type="button"
                data-colleague-handle={colleague.handle}
                disabled={isReadOnly || isBusy}
                onClick={() => handleSelectMention(colleague.handle)}
                title={`${colleague.display_name} — ${colleague.specialty}`}
                className="rounded border border-sky-200 bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-900 hover:bg-sky-100 disabled:opacity-50"
              >
                @{colleague.handle}
                {colleague.is_default ? " (lead)" : ""}
              </button>
            ))}
          </div>
        )}
      </div>

      <ul
        ref={listRef}
        aria-label="Incident channel messages"
        className="max-h-80 min-h-48 space-y-2.5 overflow-y-auto p-4 text-xs"
      >
        {messages.map((msg) => {
          const isAssistant = msg.role === "assistant";
          return (
            <li
              key={msg.id}
              data-message-role={msg.role}
              data-agent-handle={msg.agent_handle || undefined}
              className={`rounded-md border p-2.5 ${
                isAssistant
                  ? "border-sky-200 bg-sky-50/70"
                  : "border-[var(--surface-border)] bg-[var(--surface-bg)]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex flex-wrap items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <span>{msg.sender}</span>
                  {isAssistant && msg.agent_handle && (
                    <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-medium text-indigo-900">
                      @{msg.agent_handle}
                    </span>
                  )}
                  {isAssistant && (
                    <span className="rounded bg-sky-100 px-1.5 py-0.5 text-[10px] font-medium text-sky-900">
                      AI Advisory
                    </span>
                  )}
                </span>
                <span suppressHydrationWarning className="text-[11px] text-[var(--text-muted)]">
                  {msg.timestamp ? new Date(msg.timestamp).toLocaleTimeString() : ""}
                </span>
              </div>
              <p className="mt-1 whitespace-pre-wrap leading-5 text-[var(--text-primary)]">{msg.text}</p>
            </li>
          );
        })}

        {pendingUserMessage && (
          <li
            key={pendingUserMessage.id}
            className="rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5 opacity-90"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-[var(--text-primary)]">{pendingUserMessage.sender}</span>
              <span className="text-[11px] text-[var(--text-muted)]">Sending...</span>
            </div>
            <p className="mt-1 whitespace-pre-wrap leading-5 text-[var(--text-primary)]">
              {pendingUserMessage.text}
            </p>
          </li>
        )}

        {streamingReply && (
          <li
            key={streamingReply.id}
            data-testid="streaming-colleague-reply"
            aria-live="polite"
            className="rounded-md border border-sky-300 bg-sky-50/90 p-2.5"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex flex-wrap items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                <span>{streamingReply.sender}</span>
                {streamingReply.handle && (
                  <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-medium text-indigo-900">
                    @{streamingReply.handle}
                  </span>
                )}
                <span className="rounded bg-sky-100 px-1.5 py-0.5 text-[10px] font-medium text-sky-900">
                  Streaming SSE...
                </span>
              </span>
            </div>
            <p className="mt-1 whitespace-pre-wrap leading-5 text-[var(--text-primary)]">
              {streamingReply.text || "Routing request to colleague..."}
            </p>
          </li>
        )}
      </ul>

      <form onSubmit={handleSubmit} className="space-y-2 border-t border-[var(--surface-border)] p-3">
        <label htmlFor="slack-message-input" className="block text-xs font-medium text-[var(--text-muted)]">
          Message {channelName}
        </label>
        <textarea
          ref={inputRef}
          id="slack-message-input"
          name="message"
          rows={3}
          value={draftMessage}
          disabled={isReadOnly || isBusy}
          onChange={(e) => setDraftMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Post update or @mention a colleague... (Enter posts update, Shift+Enter newline)"
          className="w-full rounded border border-zinc-300 bg-white p-2 text-xs text-[var(--text-primary)] disabled:opacity-50"
        />
        <div className="flex gap-2">
          <button
            type="submit"
            disabled={isReadOnly || isBusy || !draftMessage.trim()}
            className="min-h-9 flex-1 rounded bg-[var(--track-accent)] px-3 py-1.5 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            {isSending ? "Posting..." : "Post Update"}
          </button>
          <button
            type="button"
            onClick={handleAskColleague}
            disabled={isReadOnly || isBusy || !draftMessage.trim() || !onAskAssistant}
            className="min-h-9 flex-1 rounded border border-[var(--surface-border)] bg-[var(--surface-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-card)] disabled:opacity-50"
          >
            {isAskingAssistant ? "Streaming AI..." : "Ask AI Colleague"}
          </button>
        </div>
      </form>
    </div>
  );
}
