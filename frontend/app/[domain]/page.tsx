import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { UploadScreen } from "@/components/upload/upload-screen";
import { DOMAIN_META, isDomain } from "@/lib/domains";

const DOMAINS = ["cardio", "pulmo", "neuro"] as const;

export function generateStaticParams() {
  return DOMAINS.map((domain) => ({ domain }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ domain: string }>;
}): Promise<Metadata> {
  const { domain } = await params;
  if (!isDomain(domain)) return { title: "Unknown domain" };
  return {
    title: `${DOMAIN_META[domain].name} upload`,
    description: DOMAIN_META[domain].blurb,
  };
}

export default async function DomainUploadPage({
  params,
}: {
  params: Promise<{ domain: string }>;
}) {
  const { domain } = await params;
  if (!isDomain(domain)) notFound();
  return <UploadScreen domain={domain} />;
}
