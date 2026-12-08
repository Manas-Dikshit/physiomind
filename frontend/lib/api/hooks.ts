"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { Domain, FileProbe } from "./types";
import {
  ApiError,
  deleteAnalysis,
  deleteUpload,
  getConfig,
  getJson,
  getResult,
  startAnalysis,
  uploadWithProgress,
} from "./client";

export function useConfig() {
  return useQuery({
    queryKey: ["config"],
    queryFn: ({ signal }) => getConfig(),
    staleTime: 5 * 60_000,
  });
}

export function useProbe(uploadId: string | null, initial?: FileProbe) {
  return useQuery({
    queryKey: ["probe", uploadId],
    queryFn: ({ signal }) =>
      getJson<FileProbe>(`/uploads/${encodeURIComponent(uploadId!)}/probe`, signal),
    enabled: !!uploadId,
    initialData: initial,
    staleTime: Infinity,
  });
}

export function useUpload(domain: Domain) {
  const qc = useQueryClient();
  const [progress, setProgress] = useState(0);
  const mutation = useMutation({
    mutationFn: ({ file, signal }: { file: File; signal?: AbortSignal }) =>
      uploadWithProgress(file, domain, setProgress, signal),
    onMutate: () => setProgress(0),
    onSuccess: (probe) => qc.setQueryData(["probe", probe.upload_id], probe),
  });
  return { ...mutation, progress };
}

export function useStartAnalysis(domain: Domain) {
  return useMutation({
    mutationFn: (uploadId: string) => startAnalysis(uploadId, domain),
  });
}

export function useResult(analysisId: string) {
  return useQuery({
    queryKey: ["result", analysisId],
    queryFn: ({ signal }) => getResult(analysisId, signal),
    staleTime: 30_000,
    gcTime: 5 * 60_000,
    retry: (count, error) =>
      error instanceof ApiError && error.code === "result_not_ready" && count < 20,
    retryDelay: 1500,
  });
}

export function useDeleteAnalysis() {
  return useMutation({ mutationFn: (analysisId: string) => deleteAnalysis(analysisId) });
}

export function useDeleteUpload() {
  return useMutation({ mutationFn: (uploadId: string) => deleteUpload(uploadId) });
}
