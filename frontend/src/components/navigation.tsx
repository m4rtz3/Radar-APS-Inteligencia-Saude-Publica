"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Desertos assistenciais" },
  { href: "/assistente", label: "Assistente clínico" },
];

export function Navigation() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-[1000] border-b border-slate-200 bg-white">
      <div className="mx-auto flex w-full max-w-[1600px] flex-wrap items-center justify-between gap-x-6 gap-y-1 px-4 py-3 sm:px-6 md:min-h-[72px] md:flex-nowrap md:px-8 md:py-0">
        <Link
          href="/"
          className="flex min-w-0 shrink-0 items-center gap-3 leading-tight"
          aria-label="Radar APS início"
        >
          <Image
            src="/logo-radaraps.jpeg"
            alt="Logo Radar APS"
            width={40}
            height={40}
            className="size-10 shrink-0 object-contain"
          />
          <span className="min-w-0">
            <span className="block text-base font-bold tracking-tight text-slate-950">
              radar<span className="text-teal-800">aps</span>
            </span>
            <span className="mt-0.5 block text-[10px] font-medium leading-4 text-slate-500 sm:text-[11px]">
              Observatório de atenção primária à saúde
            </span>
          </span>
        </Link>

        <nav className="flex w-full max-w-full items-center gap-4 overflow-x-auto md:w-auto md:gap-6" aria-label="Navegação principal">
          {links.map(({ href, label }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`whitespace-nowrap border-b-2 py-2 text-sm font-semibold transition-colors ${
                  active
                    ? "border-teal-800 text-slate-950"
                    : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-900"
                }`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
