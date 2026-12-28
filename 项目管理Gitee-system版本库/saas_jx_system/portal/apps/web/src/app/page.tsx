/**
 * 首页 → 永久重定向到工作台首页。
 */
import { redirect } from "next/navigation";

export default function RootPage() {
  redirect("/dashboard/home");
}
