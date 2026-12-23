import { redirect } from "next/navigation";

export default function Page() {
  redirect("/hr/attendance/settings/schedule?tab=adjustments");
}
