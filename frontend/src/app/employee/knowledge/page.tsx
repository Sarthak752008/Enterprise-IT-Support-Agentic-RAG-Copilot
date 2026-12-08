"use client";

import { EmployeeShell } from "@/components/portals/EmployeeShell";
import { KnowledgeSearchView } from "@/components/KnowledgeSearchView";

export default function EmployeeKnowledgePage() {
  return (
    <EmployeeShell section="Knowledge Base">
      <KnowledgeSearchView />
    </EmployeeShell>
  );
}
