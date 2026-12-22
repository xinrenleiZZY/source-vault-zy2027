import { getPurchasePersons } from "@/lib/product-api";
import PurchaseClient from "./PurchaseClient";

export default async function PurchasePage() {
  const persons = await getPurchasePersons().catch(() => []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📊 产品采购进度
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            采购部 · 采购进度自动提醒与执行追踪（共 {persons.length} 位采购人员）
          </p>
        </div>
      </div>

      <PurchaseClient personCount={persons.length} />
    </div>
  );
}
