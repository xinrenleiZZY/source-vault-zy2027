import { redirect } from "next/navigation";

export default function Page() {
  redirect("/hr/employees?tab=attendance");
}
