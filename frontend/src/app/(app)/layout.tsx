"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, type UserOut } from "@/lib/api";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<UserOut | null>(null);

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => router.replace("/login"));
  }, [router]);

  async function logout() {
    await api.logout();
    router.replace("/login");
  }

  if (!user) {
    return <p className="p-6 text-sm text-slate-500">Ładowanie…</p>;
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <nav className="mx-auto flex max-w-6xl items-center gap-6 px-6 py-3 text-sm">
          <Link href="/" className="font-semibold">
            PLAAI
          </Link>
          {[
            ["/", "Dashboard"],
            ["/issues", "Problemy"],
            ["/acts", "Akty"],
            ["/analyses", "Analizy"],
          ].map(([href, title]) => (
            <Link key={href} href={href} className="text-slate-600 hover:text-slate-900">
              {title}
            </Link>
          ))}
          <span className="ml-auto text-slate-500">{user.username}</span>
          <button onClick={logout} className="text-slate-600 hover:text-slate-900">
            Wyloguj
          </button>
        </nav>
      </header>
      <main className="mx-auto max-w-6xl p-6">{children}</main>
    </div>
  );
}
