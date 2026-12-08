"use client";

import { UploadCloud, X } from "lucide-react";
import { useCallback } from "react";
import { useDropzone } from "react-dropzone";

import { cn } from "@/lib/cn";
import { Button } from "@/components/ui/button";

export function UploadZone({
  onFile,
  busy,
  progress,
  fileName,
  onCancel,
  disabled,
}: {
  onFile: (file: File) => void;
  busy: boolean;
  progress: number;
  fileName: string | null;
  onCancel: () => void;
  disabled?: boolean;
}) {
  const onDrop = useCallback((accepted: File[]) => {
    if (accepted[0]) onFile(accepted[0]);
  }, [onFile]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    maxFiles: 1,
    disabled: busy || disabled,
  });

  return (
    <div
      onPaste={(e) => {
        const file = e.clipboardData.files[0];
        if (file) {
          e.preventDefault();
          onFile(file);
        }
      }}
    >
      <div
        {...getRootProps()}
        className={cn(
          "flex min-h-[220px] cursor-pointer flex-col items-center justify-center gap-3 rounded-lg border border-dashed p-6 text-center transition-colors",
          isDragActive ? "border-primary bg-primary/5" : "border-line bg-raised/40 hover:border-muted/60",
          (busy || disabled) && "pointer-events-none opacity-70",
        )}
      >
        <input {...getInputProps()} aria-label="Choose a signal file" />
        <span className="grid size-11 place-items-center rounded-full border border-line bg-card text-primary">
          <UploadCloud size={18} aria-hidden />
        </span>
        <div>
          <p className="text-md font-medium text-ink">
            {busy ? "Uploading…" : "Drop one recording, browse, or paste"}
          </p>
          <p className="mt-1 text-sm text-muted">
            The format is read from the content. The extension is only a hint.
          </p>
        </div>
        <span className="text-2xs text-faint">One file · server-side limit applies · nothing is stored in the browser</span>
      </div>

      {busy ? (
        <div className="mt-3 flex items-center gap-3">
          <div
            className="h-1.5 flex-1 overflow-hidden rounded-full bg-line"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(progress * 100)}
            aria-label="Upload progress"
          >
            <div className="h-full bg-primary transition-[width] duration-200" style={{ width: `${progress * 100}%` }} />
          </div>
          <span className="num text-2xs text-muted">{Math.round(progress * 100)}%</span>
          <Button variant="ghost" size="sm" onClick={onCancel} aria-label="Cancel upload">
            <X size={14} aria-hidden /> Cancel
          </Button>
        </div>
      ) : null}

      {!busy && fileName ? (
        <p className="mt-2 truncate text-2xs text-faint">Last file: {fileName}</p>
      ) : null}
    </div>
  );
}
