import type { Metadata, Viewport } from "next";
import "./globals.css";
import "./docs.css";
import AppShell from "@/components/AppShell";

export const metadata: Metadata = {
  title: "人事系统",
  description: "企业人事、排班与工时管理系统",
  icons: {
    icon: {
      url: "/favicon.svg?v=20261219",
      type: "image/svg+xml",
    },
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN" data-theme="light" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html:
              'try{var t=localStorage.getItem("attendance-theme");document.documentElement.dataset.theme=t==="dark"?"dark":"light";if(new URLSearchParams(location.search).get("_reauth")==="1")document.documentElement.classList.add("boot-reauth-skip")}catch(e){}',
          }}
        />
      </head>
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
