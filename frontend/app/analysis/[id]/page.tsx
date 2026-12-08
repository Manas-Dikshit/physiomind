import type { Metadata } from "next";

import { AnalysisScreen } from "@/components/analysis/analysis-screen";

export const metadata: Metadata = {
  title: "Analysis",
  description: "Parameters, findings, provenance and uncertainty for one recording.",
};

export default async function AnalysisPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AnalysisScreen analysisId={id} />;
}
