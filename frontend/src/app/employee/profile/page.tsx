"use client";

import { EmployeeShell } from "@/components/portals/EmployeeShell";
import { ProfileView } from "@/components/ProfileView";

export default function EmployeeProfilePage() {
  return (
    <EmployeeShell section="Profile">
      <ProfileView />
    </EmployeeShell>
  );
}
