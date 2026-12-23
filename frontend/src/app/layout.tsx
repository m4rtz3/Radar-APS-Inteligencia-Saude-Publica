import type { Metadata } from "next";
import { Navigation } from "@/components/navigation";

import "./globals.css";

export const metadata: Metadata = {
  title: "Radar APS | Inteligência em saúde pública",
  description:
    "Indicadores de atenção primária e consulta a protocolos nacionais do Ministério da Saúde.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="pt-BR" className="h-full antialiased">
      <body className="flex min-h-full flex-col bg-background text-foreground" suppressHydrationWarning>
        <Navigation />
        {children}
      </body>
    </html>
  );
}
