import type { Metadata } from "next";
import { cookies } from "next/headers";
import "./globals.css";
import AppShell from "@/components/AppShell";
import { getServerSession } from "@/lib/session.server";

export const metadata: Metadata = {
  title: "JXSpace 管理中心",
  description: "JXSpace 采购、产品、开发与运营业务统一入口",
};

const themeInitSnippet = `
(function(){
  try{
    var key='portal-theme';
    var saved=localStorage.getItem(key);
    var cookies=document.cookie.match(/(?:^|;\\s*)theme=(light|dark)/);
    var theme=saved || (cookies && cookies[1]) || 'light';
    document.documentElement.classList.toggle('dark', theme==='dark');
    document.documentElement.style.colorScheme=theme;
  }catch(e){}
})();
`;

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const cookieStore = await cookies();
  const theme = cookieStore.get("theme")?.value || "light";
  const session = await getServerSession();

  return (
    <html
      lang="zh-CN"
      className={theme === "dark" ? "dark" : ""}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitSnippet }} />
      </head>
      <body id="jxspace-root" suppressHydrationWarning>
        <AppShell user={session?.user || null}>{children}</AppShell>
      </body>
    </html>
  );
}
