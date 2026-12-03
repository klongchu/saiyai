"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Check, Phone, Settings, Sparkles, UserCheck, Video } from "lucide-react";
import { InfinityThread } from "@/components/brand/InfinityThread";
import { apiFetch, FamilyMember, ParentProfile, resolveMediaUrl } from "@/lib/api";

const MEMBER_STORAGE_KEY = "klongchu_active_member_slug";

const FALLBACK_MEMBERS: FamilyMember[] = [
  {
    id: "member-browser",
    slug: "browser",
    display_name_th: "เบราว์เซอร์",
    nickname_th: "เบราว์เซอร์",
    relation_type: "child",
    birth_order_label: "ลูกคนที่ 1",
    call_name_override: "",
    father_self_pronoun_override: "",
    mother_self_pronoun_override: "",
    avatar_color: "#C78637",
    portrait_url: "",
    notes_th: "",
    is_active: true,
  },
  {
    id: "member-server",
    slug: "server",
    display_name_th: "เซิฟเวอร์",
    nickname_th: "เซิฟเวอร์",
    relation_type: "child",
    birth_order_label: "ลูกคนที่ 2",
    call_name_override: "",
    father_self_pronoun_override: "",
    mother_self_pronoun_override: "",
    avatar_color: "#4C7A5A",
    portrait_url: "",
    notes_th: "",
    is_active: true,
  },
  {
    id: "member-cipher",
    slug: "cipher",
    display_name_th: "ไซเฟอร์",
    nickname_th: "ไซเฟอร์",
    relation_type: "child",
    birth_order_label: "ลูกคนที่ 3",
    call_name_override: "",
    father_self_pronoun_override: "",
    mother_self_pronoun_override: "",
    avatar_color: "#9D5C48",
    portrait_url: "",
    notes_th: "",
    is_active: true,
  },
];

const FALLBACK_PROFILES: ParentProfile[] = [
  {
    id: "father-default",
    role: "father",
    display_name_th: "คุณพ่อ",
    nickname_th: "ป๊า",
    child_name: "เบราว์เซอร์, เซิฟเวอร์ และ ไซเฟอร์",
    self_pronoun: "พ่อ",
    child_pronoun: "ลูก",
    personality_prompt: "",
    catchphrases: ["ไม่เป็นไรนะลูก", "พ่อภูมิใจในตัวลูกนะ"],
    greeting_th: "วันนี้เป็นยังไงบ้าง กินข้าวอิ่มหรือยัง",
    voice_clone_id_cloud: "",
    voice_ref_audio_local: "",
    voice_ref_text_local: "",
    voice_speed: 0.95,
    idle_video_url: "",
    portrait_url: "",
    avatar_id_cloud: "",
    avatar_source_local: "",
    is_active: true,
  },
  {
    id: "mother-default",
    role: "mother",
    display_name_th: "คุณแม่",
    nickname_th: "ม๊า",
    child_name: "เบราว์เซอร์, เซิฟเวอร์ และ ไซเฟอร์",
    self_pronoun: "แม่",
    child_pronoun: "ลูก",
    personality_prompt: "",
    catchphrases: ["แม่เป็นห่วงนะลูก", "เก่งมากเลยลูก"],
    greeting_th: "คิดถึงจังเลย วันนี้เหนื่อยไหม",
    voice_clone_id_cloud: "",
    voice_ref_audio_local: "",
    voice_ref_text_local: "",
    voice_speed: 0.95,
    idle_video_url: "",
    portrait_url: "",
    avatar_id_cloud: "",
    avatar_source_local: "",
    is_active: true,
  },
];

export default function HomePage() {
  const [profiles, setProfiles] = useState<ParentProfile[]>(FALLBACK_PROFILES);
  const [members, setMembers] = useState<FamilyMember[]>(FALLBACK_MEMBERS);
  const [activeMemberSlug, setActiveMemberSlug] = useState<string>("browser");
  const [backendConnected, setBackendConnected] = useState<boolean>(true);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("member");
    const saved = localStorage.getItem(MEMBER_STORAGE_KEY);
    const preferred = fromUrl || saved;

    Promise.all([
      apiFetch<ParentProfile[]>("/profiles"),
      apiFetch<FamilyMember[]>("/members"),
    ])
      .then(([profRows, memberRows]) => {
        if (profRows.length > 0) setProfiles(profRows);
        if (memberRows.length > 0) {
          setMembers(memberRows);
          const match = memberRows.find((m) => m.slug === preferred);
          setActiveMemberSlug(match ? match.slug : memberRows[0].slug);
        } else if (preferred) {
          setActiveMemberSlug(preferred);
        }
        setBackendConnected(true);
      })
      .catch(() => {
        setBackendConnected(false);
        if (preferred) setActiveMemberSlug(preferred);
      });
  }, []);

  const selectMember = (slug: string) => {
    setActiveMemberSlug(slug);
    localStorage.setItem(MEMBER_STORAGE_KEY, slug);
  };

  const activeMember = members.find((m) => m.slug === activeMemberSlug) || members[0];
  const ordered = [...profiles]
    .filter((p) => p.is_active !== false)
    .sort((a, b) => {
      if (a.role === "mother" && b.role !== "mother") return -1;
      if (b.role === "mother" && a.role !== "mother") return 1;
      if (a.role === "father" && b.role !== "father") return -1;
      if (b.role === "father" && a.role !== "father") return 1;
      return 0;
    });

  return (
    <main className="bg-heirloom-canvas relative min-h-[100dvh] overflow-x-clip">
      {/* Top Golden Ribbon Accent */}
      <div className="h-1 w-full bg-gradient-to-r from-transparent via-[#d49642] to-transparent opacity-80" />

      {/* Slow Drifting Ambient Warm Sunlight Orbs */}
      <div
        aria-hidden="true"
        className="animate-aurora pointer-events-none absolute -top-28 -left-24 h-80 w-80 rounded-full opacity-45 blur-3xl"
        style={{ background: "radial-gradient(circle, #f3d7a8 0%, transparent 70%)" }}
      />
      <div
        aria-hidden="true"
        className="animate-aurora pointer-events-none absolute -bottom-24 -right-24 h-96 w-96 rounded-full opacity-40 blur-3xl"
        style={{
          background: "radial-gradient(circle, #ebd0a6 0%, transparent 70%)",
          animationDelay: "-6s",
        }}
      />

      <div className="relative z-10 mx-auto flex max-w-6xl flex-col gap-8 px-5 py-8 sm:px-10 sm:py-11">
        {/* Top Utility Bar + Grand Editorial Header */}
        <header className="space-y-6 border-b border-[var(--border-warm)] pb-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex items-center gap-3 rounded-full border border-[var(--border-warm)] bg-[var(--bg-card)]/90 px-4 py-1.5 shadow-sm">
              <InfinityThread size="sm" animated={false} />
              <span className="h-3.5 w-px bg-[var(--border-warm)]" />
              <span className="text-xs font-semibold tracking-[0.18em] text-[var(--accent-honey)] uppercase">
                Klongchu · SaiYai
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <div className="glass-warm inline-flex items-center gap-2.5 rounded-full px-4 py-2 text-xs font-medium text-[var(--ink-umber)] sm:text-sm">
                <span
                  className={`status-pulse h-2.5 w-2.5 rounded-full ${
                    backendConnected
                      ? "bg-[var(--accent-sage)] text-[var(--accent-sage)]"
                      : "bg-[var(--accent-amber)] text-[var(--accent-amber)]"
                  }`}
                />
                <span>
                  {backendConnected ? "พร้อมรับสายเสมอ" : "โหมดพรีวิว (รอเชื่อมต่อ Backend)"}
                </span>
              </div>

              <Link
                href="/admin"
                className="btn-warm-outline inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold sm:text-sm"
              >
                <Settings className="h-3.5 w-3.5" />
                <span>Admin Studio</span>
              </Link>
            </div>
          </div>

          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="space-y-2.5">
              <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--ink-charcoal)] sm:text-6xl">
                <span className="text-gold-gradient">สายใย</span>{" "}
                <span className="font-normal text-[var(--ink-umber)]">ครอบครัว</span>
              </h1>
              <p className="max-w-[58ch] text-base leading-relaxed text-[var(--ink-umber)] sm:text-lg">
                สายใยครอบครัว ที่คุยกันได้เสมอ — เลือกชื่อตัวเองแล้วโทรหาคุณพ่อหรือคุณแม่ได้ทั้งแบบเห็นหน้าและคุยด้วยเสียง
              </p>
            </div>
          </div>
        </header>

        {/* Caller Identity Selector (เบราว์เซอร์ · เซิฟเวอร์ · ไซเฟอร์ · หลานๆ) */}
        <section className="glass-warm rounded-3xl p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 text-sm font-semibold text-[var(--ink-charcoal)] sm:text-base">
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[var(--bg-linen)] text-[var(--accent-honey)]">
                <UserCheck className="h-4 w-4" />
              </span>
              <span>ตอนนี้ใครกำลังจะโทรหาพ่อแม่เอ่ย?</span>
            </div>
            {activeMember && (
              <span className="rounded-full border border-[var(--border-gold-soft)] bg-[#fdf6ea] px-3.5 py-1 text-xs font-medium text-[var(--accent-honey)]">
                กำลังคุยในชื่อ <strong>{activeMember.display_name_th}</strong> · เชื่อมความทรงจำอัตโนมัติ
              </span>
            )}
          </div>

          <div className="mt-4 flex flex-wrap gap-3">
            {members.map((m) => {
              const selected = m.slug === activeMember?.slug;
              return (
                <button
                  key={m.slug}
                  type="button"
                  onClick={() => selectMember(m.slug)}
                  className={`group relative flex items-center gap-3 rounded-2xl border px-4 py-3 text-left transition-all ${
                    selected
                      ? "border-[var(--accent-amber)] bg-gradient-to-br from-[#fffaf0] to-[#f9ebd2] shadow-[0_10px_24px_-12px_rgba(198,131,45,0.45)] ring-1 ring-[var(--accent-amber)]"
                      : "border-[var(--border-warm)] bg-[var(--bg-card)]/90 hover:-translate-y-0.5 hover:border-[var(--accent-amber)]/70 hover:bg-[#fffaf0]"
                  }`}
                >
                  <span
                    className="flex h-10 w-10 items-center justify-center rounded-full text-sm font-bold text-white shadow-inner ring-2 ring-white/80"
                    style={{ backgroundColor: m.avatar_color || "#C78637" }}
                  >
                    {m.display_name_th.slice(0, 2)}
                  </span>
                  <div className="pr-1">
                    <p className="text-sm font-semibold text-[var(--ink-charcoal)] sm:text-base">
                      {m.display_name_th}
                    </p>
                    <p className="text-xs text-[var(--ink-umber)]">
                      {m.birth_order_label || (m.relation_type === "grandchild" ? "หลาน" : "ลูก")}
                    </p>
                  </div>
                  {selected && (
                    <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-amber)] text-white shadow-sm">
                      <Check className="h-3 w-3 stroke-[3]" />
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>

        {/* Parent & Relative Cards */}
        <section
          className={`grid grid-cols-1 gap-7 md:grid-cols-2 ${
            ordered.length >= 3 ? "xl:grid-cols-3" : ""
          }`}
        >
          {ordered.map((parent, idx) => {
            const portrait = resolveMediaUrl(parent.portrait_url);
            const isMother = parent.role === "mother";
            const isFather = parent.role === "father";
            const badgeText = isMother
              ? "อ้อมกอดของแม่"
              : isFather
                ? "กำลังใจของพ่อ"
                : `สายใยจาก${parent.nickname_th || parent.display_name_th}`;
            const memberParam = activeMember ? `&member=${encodeURIComponent(activeMember.slug)}` : "";
            return (
              <motion.article
                key={parent.role}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{
                  type: "spring",
                  stiffness: 260,
                  damping: 24,
                  delay: idx * 0.09,
                }}
                className="card-heirloom group relative flex flex-col justify-between overflow-hidden rounded-[2rem] p-6 sm:p-8"
              >
                <div className="space-y-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-gold-soft)] bg-[var(--bg-linen)]/80 px-3.5 py-1 text-xs font-semibold text-[var(--accent-honey)]">
                      <Sparkles className="h-3.5 w-3.5 text-[var(--accent-amber)]" />
                      {badgeText}
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eef5f0] px-3 py-1 text-xs font-semibold text-[var(--accent-sage)]">
                      <span className="h-2 w-2 rounded-full bg-[var(--accent-sage)]" />
                      ออนไลน์อยู่บ้าน
                    </span>
                  </div>

                  {/* Heirloom Portrait Frame */}
                  <div className="relative aspect-[16/11] w-full overflow-hidden rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-linen)] shadow-inner">
                    {portrait ? (
                      <>
                        <img
                          src={portrait}
                          alt={parent.display_name_th}
                          className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.04]"
                        />
                        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#221b15]/30 via-transparent to-transparent" />
                      </>
                    ) : (
                      <div
                        className="relative flex h-full w-full flex-col items-center justify-center gap-3 px-6 text-center"
                        style={{
                          background:
                            "radial-gradient(circle at 50% 38%, #fffaf1 0%, #f5ead8 55%, #e8d5b8 100%)",
                        }}
                      >
                        <div className="relative flex items-center justify-center">
                          <span className="pointer-events-none absolute h-32 w-32 rounded-full border border-[#d4ae79]/35" />
                          <span className="pointer-events-none absolute h-28 w-28 rounded-full border border-[#c6832d]/25" />
                          <div className="flex h-24 w-24 items-center justify-center rounded-full border-2 border-[#d4ae79] bg-gradient-to-b from-[#fffdf9] to-[#faefd9] font-display text-4xl font-bold text-[var(--accent-honey)] shadow-[0_12px_28px_-12px_rgba(148,89,22,0.45)] transition-transform duration-500 group-hover:scale-105">
                            {parent.nickname_th || parent.self_pronoun}
                          </div>
                        </div>
                        <p className="text-xs font-medium text-[var(--ink-umber)]">
                          อัปโหลดรูปและคลิปวิดีโอได้ที่หน้าตั้งค่าผู้ปกครอง
                        </p>
                      </div>
                    )}
                  </div>

                  <div className="space-y-3">
                    <div className="flex items-baseline gap-2.5">
                      <h2 className="font-display text-3xl font-bold tracking-tight text-[var(--ink-charcoal)]">
                        {parent.display_name_th}
                      </h2>
                      {parent.nickname_th && (
                        <span className="rounded-full bg-[var(--bg-linen)] px-2.5 py-0.5 text-sm font-medium text-[var(--ink-umber)]">
                          {parent.nickname_th}
                        </span>
                      )}
                    </div>
                    <blockquote className="rounded-r-2xl border-l-2 border-[var(--accent-amber)] bg-[var(--bg-cream)]/85 px-4 py-2.5 text-base leading-relaxed text-[var(--ink-umber)]">
                      “ว่าไง{activeMember?.display_name_th || parent.child_pronoun || "ลูก"} {parent.greeting_th}”
                    </blockquote>
                  </div>
                </div>

                {/* Bottom-pinned symmetrical Call CTA buttons */}
                <div className="mt-7 grid grid-cols-1 gap-3 pt-1 sm:grid-cols-2">
                  <Link
                    href={`/call?role=${encodeURIComponent(parent.role)}&mode=video${memberParam}`}
                    className="btn-gold flex items-center justify-center gap-2.5 rounded-2xl px-5 py-3.5 text-base font-semibold"
                  >
                    <Video className="h-5 w-5" />
                    <span>วิดีโอคอล</span>
                  </Link>
                  <Link
                    href={`/call?role=${encodeURIComponent(parent.role)}&mode=voice${memberParam}`}
                    className="btn-warm-outline flex items-center justify-center gap-2.5 rounded-2xl px-5 py-3.5 text-base font-semibold"
                  >
                    <Phone className="h-5 w-5" />
                    <span>โทรด้วยเสียง</span>
                  </Link>
                </div>
              </motion.article>
            );
          })}
        </section>

        <footer className="flex flex-col items-center justify-between gap-4 border-t border-[var(--border-warm)] pt-6 text-sm text-[var(--ink-umber)] sm:flex-row">
          <p>สายใย (SaiYai) by Klongchu — เพราะความรักของพ่อแม่อยู่ข้างลูกตลอดไป</p>
          <Link
            href="/admin"
            className="btn-warm-outline inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold"
          >
            <Settings className="h-3.5 w-3.5" />
            <span>ตั้งค่าสำหรับผู้ปกครอง (Admin Studio)</span>
          </Link>
        </footer>
      </div>
    </main>
  );
}
