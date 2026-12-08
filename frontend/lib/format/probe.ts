const FORMAT_LABELS: Record<string, string> = {
  edf: "EDF",
  "edf+": "EDF+",
  bdf: "BDF",
  "bdf+": "BDF+",
  "text-delimited": "delimited text",
  xml: "XML",
  "wfdb-header": "WFDB header",
  "image/png": "PNG image",
  "image/jpeg": "JPEG image",
  gif: "GIF image",
  tiff: "TIFF image",
  pdf: "PDF document",
};

const CAPABILITY_LABELS: Record<string, string> = {
  heart_rate: "Heart rate",
  rr_distribution: "RR distribution",
  short_term_variability: "Short-term variability",
  qt_interval: "QT interval",
  frontal_axis: "Frontal axis",
  source_reconstruction_3d: "3-D source reconstruction",
  fvc_fev1: "FVC / FEV1",
  tidal_rate: "Tidal rate",
  resistance_compliance: "Resistance and compliance",
  predicted_value_comparison: "Comparison with predicted values",
  dominant_frequency: "Dominant frequency",
  band_power: "Band power",
  channel_relationships: "Channel relationships",
  source_localisation: "Source localisation",
};

export function formatLabel(format: string | null): string {
  if (!format) return "unrecognised";
  return FORMAT_LABELS[format] ?? format;
}

export function capabilityLabel(capability: string): string {
  return CAPABILITY_LABELS[capability] ?? capability.replaceAll("_", " ");
}

export function modalityLabel(modality: string): string {
  if (modality === "ecg") return "ECG";
  if (modality === "resp") return "respiratory";
  if (modality === "eeg") return "EEG";
  return "not confirmed";
}

export function severityTone(severity: "info" | "warning" | "error"): "info" | "warn" | "danger" {
  if (severity === "error") return "danger";
  if (severity === "warning") return "warn";
  return "info";
}
