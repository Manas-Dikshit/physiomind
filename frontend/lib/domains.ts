import type { Domain, Modality } from "./api/types";

export const DOMAIN_META: Record<
  Domain,
  { name: string; short: string; signal: string; accent: string; blurb: string; formats: string }
> = {
  cardio: {
    name: "CardioMind",
    short: "Cardio",
    signal: "ECG",
    accent: "var(--cardio)",
    blurb: "Rate, rhythm timing, beat morphology and frontal axis from surface leads.",
    formats: "EDF, EDF+, BDF, delimited text",
  },
  pulmo: {
    name: "PulmoMind",
    short: "Pulmo",
    signal: "respiratory flow and volume",
    accent: "var(--pulmo)",
    blurb: "Forced spirometry indices, tidal pattern and mechanics when pressure is present.",
    formats: "delimited text, EDF with flow or volume channels",
  },
  neuro: {
    name: "NeuroMind",
    short: "Neuro",
    signal: "EEG",
    accent: "var(--neuro)",
    blurb: "Band power, aperiodic slope, bursts and channel relationships across electrodes.",
    formats: "EDF, EDF+, BDF, delimited text",
  },
};

export function isDomain(value: string): value is Domain {
  return value === "cardio" || value === "pulmo" || value === "neuro";
}

export function domainForModality(modality: Modality): Domain | null {
  if (modality === "ecg") return "cardio";
  if (modality === "resp") return "pulmo";
  if (modality === "eeg") return "neuro";
  return null;
}
