import { getPurchasePersons } from "@/lib/product-api";
import PurchasePersonsClient from "./PurchasePersonsClient";

export default async function PurchasePersonsPage() {
  const persons = await getPurchasePersons().catch(() => []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            👥 采购人员管理
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            管理采购提醒的接收人（共 {persons.length} 人）· 角色：采购 / 负责人 / 金萍
          </p>
        </div>
      </div>

      <PurchasePersonsClient persons={persons} />
    </div>
  );
}
