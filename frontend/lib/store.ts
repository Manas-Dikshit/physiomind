"use client";

import { create } from "zustand";

import type { Provenance } from "./api/types";

interface EvidenceDrawer {
  evidence: Provenance | null;
  open: (evidence: Provenance) => void;
  close: () => void;
}

/** UI-only state: which provenance record the drawer shows. */
export const useEvidenceDrawer = create<EvidenceDrawer>((set) => ({
  evidence: null,
  open: (evidence) => set({ evidence }),
  close: () => set({ evidence: null }),
}));
