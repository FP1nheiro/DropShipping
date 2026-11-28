import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { HealthProvider } from "@/lib/health";
import { DemoBanner } from "@/components/DemoBanner";
import { Sidebar } from "@/components/Nav";

export const metadata: Metadata = {
  title: { default: "Global Hunter AI", template: "%s · Global Hunter AI" },
  description: "Inteligência comercial local para pesquisa de dropshipping internacional.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#0f1115", colorScheme: "dark" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>
        <a href="#conteudo" className="skip-link">
          Pular para o conteúdo
        </a>
        <HealthProvider>
          <div className="sticky top-0 z-40">
            <DemoBanner />
          </div>
          <div className="md:flex">
            <Sidebar />
            <main id="conteudo" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 md:px-8">
              <div className="mx-auto max-w-[1400px]">{children}</div>
            </main>
          </div>
        </HealthProvider>
      </body>
    </html>
  );
}
