import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [
      { source: "/openapi.json", destination: "/api/openapi" },
    ];
  },
  async redirects() {
    return [
      { source: "/", destination: "/hr/workbench", permanent: false },
      { source: "/overview", destination: "/hr/workbench", permanent: false },
      { source: "/overview/search", destination: "/hr/workbench", permanent: false },
      { source: "/overview/schedules", destination: "/hr/attendance/scheduling/calendar", permanent: false },
      { source: "/schedules", destination: "/hr/attendance/scheduling/calendar", permanent: false },
      { source: "/schedules/generate", destination: "/hr/attendance/scheduling/calendar?generate=1", permanent: false },
      { source: "/schedules/import-preview", destination: "/hr/attendance/scheduling/import-preview", permanent: false },
      { source: "/schedules/adjustments", destination: "/hr/attendance/settings/schedule?tab=adjustments", permanent: false },
      { source: "/schedules/anomalies", destination: "/hr/attendance/logs?tab=anomalies", permanent: false },
      { source: "/schedules/submissions", destination: "/hr/attendance/logs?tab=submissions", permanent: false },
      { source: "/rules", destination: "/hr/attendance/settings/rules", permanent: false },
      { source: "/rules/bindings", destination: "/hr/attendance/settings/bindings", permanent: false },
      { source: "/rules/calendar", destination: "/hr/attendance/settings/calendar", permanent: false },
      { source: "/organization", destination: "/hr/employees", permanent: false },
      { source: "/hr/employees/attendance-table", destination: "/hr/employee-attendance", permanent: false },
      { source: "/organization/employees", destination: "/hr/attendance/settings/attendance-shifts?tab=assignments", permanent: false },
      { source: "/organization/companies", destination: "/hr/system/companies", permanent: false },
      { source: "/organization/connectors", destination: "/hr/integration/connectors", permanent: false },
      { source: "/organization/shifts", destination: "/hr/attendance/settings/shifts", permanent: false },
      { source: "/system/config", destination: "/hr/system/settings", permanent: false },
      { source: "/system/settings", destination: "/hr/system/settings", permanent: false },
      { source: "/system/audit", destination: "/hr/system/audit", permanent: false },
    ];
  },
  experimental: {
    serverActions: {
      bodySizeLimit: "2mb",
    },
  },
};

export default nextConfig;
