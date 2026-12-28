"use client";

import dynamic from "next/dynamic";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[360px] items-center justify-center bg-[var(--surface-bg)] text-xs text-[var(--text-muted)]">
      Loading Monaco Editor...
    </div>
  ),
});

export function SweCodeEditor({
  fileMetaMap,
  files,
  activeFile,
  onSelectFile,
  onChangeFileContent,
  onSaveDraft,
  isSaving,
  isDirty,
  isReadOnly,
  submittedFiles,
}) {
  const filePaths = Object.keys(files);
  const currentPath = activeFile && files[activeFile] !== undefined ? activeFile : filePaths[0] || "";
  const currentLanguage = fileMetaMap?.[currentPath]?.language || "plaintext";
  const isSubmittedSnapshotAvailable = Boolean(submittedFiles && typeof submittedFiles === "object");

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--surface-border)] px-3 py-2">
        <div
          role="tablist"
          aria-label="Workspace files"
          className="flex flex-nowrap items-center gap-1 overflow-x-auto"
        >
          {filePaths.map((path) => {
            const selected = path === currentPath;
            return (
              <button
                key={path}
                type="button"
                role="tab"
                id={`file-tab-${path}`}
                aria-selected={selected}
                onClick={() => onSelectFile(path)}
                className="relative shrink-0 whitespace-nowrap px-3 py-1.5 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[selected=true]:border-b-2 aria-[selected=true]:border-[var(--track-accent)] aria-[selected=true]:text-[var(--text-primary)]"
              >
                {path}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-[var(--text-muted)]">
            {isReadOnly
              ? isSubmittedSnapshotAvailable
                ? "Submitted snapshot locked"
                : "Read-only"
              : isDirty
                ? "Unsaved draft"
                : "Draft saved"}
          </span>
          {!isReadOnly && (
            <button
              type="button"
              onClick={onSaveDraft}
              disabled={isSaving || !isDirty}
              className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
            >
              {isSaving ? "Saving..." : "Save Draft"}
            </button>
          )}
        </div>
      </div>

      <div
        role="tabpanel"
        aria-labelledby={currentPath ? `file-tab-${currentPath}` : undefined}
        className="h-[360px] w-full"
      >
        {currentPath ? (
          <MonacoEditor
            height="360px"
            path={currentPath}
            language={currentLanguage}
            value={files[currentPath] ?? ""}
            theme="vs-dark"
            saveViewState
            onChange={(value) => {
              if (!isReadOnly) {
                onChangeFileContent(currentPath, value ?? "");
              }
            }}
            options={{
              minimap: { enabled: false },
              fontSize: 13,
              wordWrap: "on",
              readOnly: isReadOnly,
              scrollBeyondLastLine: false,
            }}
          />
        ) : (
          <p className="p-4 text-xs text-[var(--text-muted)]">No files configured for this scenario.</p>
        )}
      </div>
    </div>
  );
}
