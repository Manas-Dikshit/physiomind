export interface GlossaryEntry {
  term: string;
  definition: string;
}

/** Plain-language definitions shared by tooltips, the report and /methods. */
export const GLOSSARY: Record<string, GlossaryEntry> = {
  "evidence-class": {
    term: "Evidence class",
    definition:
      "How directly a value comes from the recording. Measured: present in the signal. Estimated: recovered under stated assumptions with an interval. Hypothesis: plausible but not established. Unknown: the recording cannot support an answer.",
  },
  interval: {
    term: "Interval",
    definition:
      "A range that reflects the uncertainty of an estimate. Values are rounded to the precision the interval supports, never finer.",
  },
  identifiability: {
    term: "Identifiability",
    definition:
      "Whether a parameter can be recovered from this signal at all. Some quantities are only weakly constrained, only recoverable in combination, or not recoverable without information the file does not contain.",
  },
  unknown: {
    term: "Unknown",
    definition:
      "A deliberate result, not a missing value. The card states why the recording cannot answer, and what would make the answer possible.",
  },
  coherence: {
    term: "Coherence",
    definition:
      "How consistently two channels vary together at a given frequency. Nearby electrodes and a shared reference also produce it, so it is not by itself evidence of shared neural activity.",
  },
  "volume-conduction": {
    term: "Volume conduction",
    definition:
      "The spread of electrical fields through scalp, skull and skin. It makes separate electrodes pick up the same source, which inflates apparent channel relationships.",
  },
  "aperiodic-exponent": {
    term: "Aperiodic exponent",
    definition:
      "The slope of the background spectrum on log–log axes. It describes how power falls with frequency, separate from any distinct peak.",
  },
  fev1: {
    term: "FEV1",
    definition:
      "The volume exhaled in the first second of a forced expiration. Time zero is back-extrapolated from the peak-flow tangent.",
  },
  fvc: {
    term: "FVC",
    definition:
      "Forced vital capacity: the total volume exhaled during a forced expiration, from the back-extrapolated start.",
  },
  pef: {
    term: "PEF",
    definition: "Peak expiratory flow: the highest flow reached during a forced expiration.",
  },
  fef50: {
    term: "FEF50",
    definition: "Instantaneous expiratory flow at the point where half of the forced vital capacity has been exhaled.",
  },
  qtc: {
    term: "QTc",
    definition:
      "The QT interval adjusted for heart rate. The adjustment formula is an assumption, so the value is an estimate, not a measurement.",
  },
  "r-peak": {
    term: "R peak",
    definition: "The sharpest deflection of the QRS complex, used as the timing anchor for each beat.",
  },
  "rank-explanation": {
    term: "Rank explanation",
    definition:
      "The plain-language reason this finding sits at this position in the priority queue, including which criteria were unknown.",
  },
  "clinical-claim": {
    term: "Signal property",
    definition:
      "Everything reported here describes the recording itself. No statement about a person's condition is made or implied.",
  },
};

export function glossaryEntry(key: string): GlossaryEntry | null {
  return GLOSSARY[key] ?? null;
}
