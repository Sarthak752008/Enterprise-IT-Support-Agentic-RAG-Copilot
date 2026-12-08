"use client";

import { SupportShell } from "@/components/portals/SupportShell";
import { ProfileView } from "@/components/ProfileView";

export default function SupportProfilePage() {
  return (
    <SupportShell section="Profile">
      <ProfileView />
    </SupportShell>
  );
}
