import Link from "next/link";

export default function HrPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          👥 人事部
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          人事管理模块（功能开发中）
        </p>
      </div>

      <div
        className="rounded-xl p-12 flex flex-col items-center justify-center text-center"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <div className="text-6xl mb-4">🚧</div>
        <h2 className="text-lg font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
          人事管理模块
        </h2>
        <p className="text-sm mb-6 max-w-md" style={{ color: "var(--text-secondary)" }}>
          该模块正在开发中，敬请期待。
        </p>
        <Link
          href="/dashboard"
          className="px-4 py-2 rounded-lg text-sm font-medium text-white transition-opacity hover:opacity-90"
          style={{ backgroundColor: "var(--accent-blue)" }}
        >
          返回仪表盘
        </Link>
      </div>
    </div>
  );
}
