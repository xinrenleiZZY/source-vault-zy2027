import { redirect } from "next/navigation";

export default function Page() {
  redirect("/hr/attendance/logs?tab=submissions");
}
