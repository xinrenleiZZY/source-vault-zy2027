import PurchaseLogsClient from "./PurchaseLogsClient";

export default function PurchaseLogsPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📜 采购提醒日志
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            查看每次采购提醒的详细运行日志
          </p>
        </div>
      </div>

      <PurchaseLogsClient />
    </div>
  );
}
