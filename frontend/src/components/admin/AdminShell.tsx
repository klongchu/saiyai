"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowLeft, Cpu, Database, History, Lock, LogOut, UserCheck } from "lucide-react";
import { InfinityThread } from "@/components/brand/InfinityThread";
import { apiFetch } from "@/lib/api";

const TOKEN_STORAGE_KEY = "klongchu_admin_token";

export function useAdminToken() {
  const [token, setToken] = useState<string>("");

  useEffect(() => {
    const saved = sessionStorage.getItem(TOKEN_STORAGE_KEY) || "";
    setToken(saved);
  }, []);

  const saveToken = (newToken: string) => {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setToken(newToken);
  };

  const clearToken = () => {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken("");
  };

  return { token, saveToken, clearToken };
}

export function AdminShell({
  children,
}: {
  children: (token: string) => React.ReactNode;
}) {
  const pathname = usePathname();
  const { token, saveToken, clearToken } = useAdminToken();
  const [pin, setPin] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ token: string }>("/admin/verify-pin", {
        method: "POST",
        body: JSON.stringify({ pin }),
      });
      saveToken(res.token);
      setPin("");
    } catch {
      setError("รหัส PIN ไม่ถูกต้อง (ค่าเริ่มต้นใน dev คือ 2468)");
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[var(--bg-cream)] px-6">
        <form
          onSubmit={handleVerify}
          className="w-full max-w-md rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-8 shadow-sm"
        >
          <div className="flex items-center justify-between">
            <InfinityThread size="sm" animated={false} />
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs text-[var(--ink-umber)] hover:text-[var(--ink-charcoal)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              กลับหน้าหลัก
            </Link>
          </div>
          <div className="mt-6 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[var(--bg-linen)] text-[var(--accent-honey)]">
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <h1 className="font-display text-2xl font-bold text-[var(--ink-charcoal)]">
                Admin Studio
              </h1>
              <p className="text-sm text-[var(--ink-umber)]">
                กรุณากรอก PIN ผู้ปกครองเพื่อจัดการระบบ
              </p>
            </div>
          </div>

          <input
            type="password"
            inputMode="numeric"
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            placeholder="กรอกรหัส PIN (ค่าเริ่มต้น 2468)"
            className="mt-6 w-full rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-4 py-3 text-center text-lg tracking-[0.3em] focus:border-[var(--accent-amber)] focus:outline-none"
            autoFocus
          />

          {error && <p className="mt-3 text-center text-sm text-[var(--accent-terracotta)]">{error}</p>}

          <button
            type="submit"
            disabled={loading || !pin}
            className="mt-5 w-full rounded-2xl bg-[var(--accent-amber)] py-3 font-semibold text-[#fffdf9] transition-colors hover:bg-[var(--accent-honey)] disabled:opacity-50"
          >
            {loading ? "กำลังตรวจสอบ..." : "เข้าสู่หน้าจัดการระบบ"}
          </button>
        </form>
      </main>
    );
  }

  const navItems = [
    { href: "/admin/engine", label: "Hybrid Engine", icon: Cpu },
    { href: "/admin/memories", label: "คลังความจำครอบครัว", icon: Database },
    { href: "/admin/profiles", label: "โปรไฟล์พ่อแม่ & ลูกหลาน", icon: UserCheck },
    { href: "/admin/history", label: "ประวัติการคุย", icon: History },
  ];

  return (
    <div className="min-h-screen bg-[var(--bg-cream)]">
      <header className="border-b border-[var(--border-warm)] bg-[var(--bg-card)] px-6 py-4">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-warm)] px-3 py-1.5 text-xs font-medium text-[var(--ink-umber)] hover:text-[var(--ink-charcoal)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              หน้าหลักลูก
            </Link>
            <div className="flex items-center gap-2">
              <InfinityThread size="sm" animated={false} />
              <span className="font-display text-lg font-bold">สายใย Admin Studio · by Klongchu</span>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href || (pathname === "/admin" && item.href === "/admin/engine");
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "bg-[var(--accent-amber)] text-[#fffdf9]"
                      : "bg-[var(--bg-linen)] text-[var(--ink-charcoal)] hover:bg-[#e8dcc9]"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
            <button
              type="button"
              onClick={clearToken}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-warm)] px-3 py-2 text-xs text-[var(--ink-umber)] hover:text-[var(--accent-terracotta)]"
            >
              <LogOut className="h-3.5 w-3.5" />
              ออก
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">{children(token)}</main>
    </div>
  );
}
