import { redirect } from "next/navigation";

export default function Page() {
  redirect("/hr/attendance/settings/attendance-shifts?tab=shifts");
}
