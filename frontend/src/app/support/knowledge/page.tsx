"use client";

import { SupportShell } from "@/components/portals/SupportShell";
import { KnowledgeSearchView } from "@/components/KnowledgeSearchView";

export default function SupportKnowledgePage() {
  return (
    <SupportShell section="Knowledge Base">
      <KnowledgeSearchView enableDiagnostics />
    </SupportShell>
  );
}
