/**
 * 首页 → 永久重定向到 /dashboard
 */
import { redirect } from "next/navigation";

export default function RootPage() {
  redirect("/dashboard");
}
