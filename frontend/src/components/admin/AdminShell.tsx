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
      <main className="bg-heirloom-canvas relative flex min-h-[100dvh] items-center justify-center overflow-hidden px-6 py-10">
        <div
          aria-hidden="true"
          className="animate-aurora pointer-events-none absolute -top-24 -right-24 h-80 w-80 rounded-full opacity-45 blur-3xl"
          style={{ background: "radial-gradient(circle, #f1d3a2 0%, transparent 70%)" }}
        />

        <form
          onSubmit={handleVerify}
          className="glass-warm relative z-10 w-full max-w-md rounded-[2rem] p-8 sm:p-9"
        >
          <div className="flex items-center justify-between">
            <InfinityThread size="sm" animated={false} />
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-[var(--bg-card)]/90 px-3.5 py-1.5 text-xs font-medium text-[var(--ink-umber)] hover:border-[var(--accent-amber)] hover:text-[var(--ink-charcoal)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              กลับหน้าหลัก
            </Link>
          </div>
          <div className="mt-7 flex items-center gap-3.5">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border-gold-soft)] bg-gradient-to-b from-[#fffaf0] to-[#f4e6cf] text-[var(--accent-honey)] shadow-sm">
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <h1 className="font-display text-2xl font-bold tracking-tight text-[var(--ink-charcoal)]">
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
            className="tabular-nums mt-7 w-full rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-4 py-3.5 text-center text-lg font-semibold tracking-[0.35em] shadow-inner focus:border-[var(--accent-amber)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-amber)]/20"
            autoFocus
          />

          {error && (
            <div className="mt-3.5 rounded-xl border border-[#c24f38]/25 bg-[#fdf1ed] px-4 py-2.5 text-center text-sm text-[var(--accent-terracotta)]">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading || !pin}
            className="btn-gold mt-5 w-full rounded-2xl py-3.5 text-base font-semibold disabled:pointer-events-none disabled:opacity-50"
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
    <div className="bg-heirloom-canvas min-h-[100dvh]">
      <div className="h-1 w-full bg-gradient-to-r from-transparent via-[#d49642] to-transparent opacity-80" />
      <header className="glass-warm sticky top-0 z-30 border-b border-[var(--border-warm)] px-5 py-3.5 sm:px-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <Link
              href="/"
              className="btn-warm-outline inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              หน้าหลักลูก
            </Link>
            <div className="flex items-center gap-2.5">
              <InfinityThread size="sm" animated={false} />
              <span className="font-display text-lg font-bold tracking-tight text-[var(--ink-charcoal)]">
                สายใย Admin Studio · by Klongchu
              </span>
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
                  className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-all ${
                    active
                      ? "bg-gradient-to-r from-[#d4933b] to-[#b5711f] text-[#fffdf9] shadow-[0_8px_18px_-6px_rgba(181,113,31,0.55)]"
                      : "border border-[var(--border-warm)] bg-[var(--bg-card)]/90 text-[var(--ink-charcoal)] hover:border-[var(--accent-amber)] hover:bg-[#fdf6ea]"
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
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-[var(--bg-card)]/80 px-3.5 py-2 text-xs font-medium text-[var(--ink-umber)] hover:border-[#c24f38]/40 hover:bg-[#fdf1ed] hover:text-[var(--accent-terracotta)]"
            >
              <LogOut className="h-3.5 w-3.5" />
              ออก
            </button>
          </nav>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-6xl px-5 py-8 sm:px-8">{children(token)}</main>
    </div>
  );
}
