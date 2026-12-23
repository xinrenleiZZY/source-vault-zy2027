import { redirect } from "next/navigation";

export default function Page() {
  redirect("/hr/attendance/scheduling/calendar?generate=1");
}
