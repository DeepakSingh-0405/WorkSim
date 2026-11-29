"use client";

import { useState } from "react";

export function SweSlackPanel({ messages, onSendMessage, isSending, isReadOnly }) {
  const [draftMessage, setDraftMessage] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    const text = draftMessage.trim();
    if (!text || isSending || isReadOnly) return;
    setDraftMessage("");
    await onSendMessage(text);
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
        <h2 className="text-sm font-semibold text-[var(--text-primary)]">#incident-checkout</h2>
        <p className="text-xs text-[var(--text-muted)]">
          Team channel · AI colleagues join in Part C (Chunk C1)
        </p>
      </div>

      <ul
        aria-label="Incident channel messages"
        className="max-h-80 min-h-48 space-y-2.5 overflow-y-auto p-4 text-xs"
      >
        {messages.map((msg) => (
          <li
            key={msg.id}
            className="rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-[var(--text-primary)]">{msg.sender}</span>
              <span className="text-[11px] text-[var(--text-muted)]">
                {msg.timestamp ? new Date(msg.timestamp).toLocaleTimeString() : ""}
              </span>
            </div>
            <p className="mt-1 whitespace-pre-wrap leading-5 text-[var(--text-primary)]">{msg.text}</p>
          </li>
        ))}
      </ul>

      <form onSubmit={handleSubmit} className="space-y-2 border-t border-[var(--surface-border)] p-3">
        <label htmlFor="slack-message-input" className="block text-xs font-medium text-[var(--text-muted)]">
          Post update to #incident-checkout
        </label>
        <textarea
          id="slack-message-input"
          name="message"
          rows={3}
          value={draftMessage}
          disabled={isReadOnly || isSending}
          onChange={(e) => setDraftMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Share findings or ETA... (Enter to send, Shift+Enter for newline)"
          className="w-full rounded border border-zinc-300 bg-white p-2 text-xs text-[var(--text-primary)] disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={isReadOnly || isSending || !draftMessage.trim()}
          className="min-h-9 w-full rounded bg-[var(--track-accent)] px-3 py-1.5 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
        >
          {isSending ? "Sending..." : "Send"}
        </button>
      </form>
    </div>
  );
}
