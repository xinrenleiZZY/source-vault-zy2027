import { getPersons } from "@/lib/product-api";
import PersonsClient from "./PersonsClient";

export default async function PersonsPage() {
  const persons = await getPersons().catch(() => []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            👥 人员管理
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            管理各人员的提醒开关（共 {persons.length} 人）
          </p>
        </div>
      </div>

      <PersonsClient persons={persons} />
    </div>
  );
}
