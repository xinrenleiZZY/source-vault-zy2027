import AbnormalClient from "./AbnormalClient";
import { getAbnormalReports } from "@/lib/product-api";

export const dynamic = "force-dynamic";

export default async function AbnormalPage() {
  const reports = await getAbnormalReports().catch(() => []);
  return <AbnormalClient reports={reports} />;
}
