import { redirect } from "next/navigation";

export default function LegacyApprovalCenterPage() {
  redirect("/approval/pending");
}
