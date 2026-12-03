"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Phone, Settings, Sparkles, UserCheck, Video } from "lucide-react";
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
  const ordered = [...profiles].sort((a, b) =>
    a.role === "mother" && b.role === "father" ? -1 : 1
  );

  return (
    <main className="relative min-h-screen overflow-hidden bg-[var(--bg-cream)] px-5 py-10 sm:px-10">
      <div
        className="pointer-events-none absolute inset-0 opacity-60"
        style={{
          backgroundImage:
            "radial-gradient(circle at 18% 12%, #f1e3ce 0%, transparent 46%), radial-gradient(circle at 86% 84%, #ead8be 0%, transparent 45%)",
        }}
      />

      <div className="relative mx-auto flex max-w-5xl flex-col gap-8">
        {/* Editorial Warm Header */}
        <header className="flex flex-col items-start justify-between gap-6 border-b border-[var(--border-warm)] pb-7 sm:flex-row sm:items-end">
          <div className="space-y-3">
            <div className="flex items-center gap-3">
              <InfinityThread size="sm" animated={false} />
              <span className="text-xs font-medium tracking-[0.18em] text-[var(--accent-honey)] uppercase">
                Klongchu · SaiYai
              </span>
            </div>
            <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--ink-charcoal)] sm:text-5xl">
              สายใย <span className="font-normal text-[var(--ink-umber)]">ครอบครัว</span>
            </h1>
            <p className="max-w-xl text-base leading-relaxed text-[var(--ink-umber)] sm:text-lg">
              สายใยครอบครัว ที่คุยกันได้เสมอ — เลือกชื่อตัวเองแล้วโทรหาคุณพ่อหรือคุณแม่ได้เลย
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-full border border-[var(--border-warm)] bg-[var(--bg-card)] px-4 py-2 text-sm text-[var(--ink-umber)]">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                backendConnected ? "bg-[var(--accent-sage)]" : "bg-[var(--accent-amber)]"
              }`}
            />
            <span>{backendConnected ? "พร้อมรับสายเสมอ" : "โหมดพรีวิว (รอเชื่อมต่อ Backend)"}</span>
          </div>
        </header>

        {/* Caller Identity Selector (เบราว์เซอร์ · เซิฟเวอร์ · ไซเฟอร์ · หลานๆ) */}
        <section className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink-charcoal)]">
              <UserCheck className="h-4 w-4 text-[var(--accent-amber)]" />
              <span>ตอนนี้ใครกำลังจะโทรหาพ่อแม่เอ่ย?</span>
            </div>
            {activeMember && (
              <span className="text-xs text-[var(--ink-umber)]">
                ระบบจะเรียกชื่อ <strong>{activeMember.display_name_th}</strong> และดึงความทรงจำของ{" "}
                <strong>{activeMember.display_name_th}</strong> ให้อัตโนมัติ
              </span>
            )}
          </div>

          <div className="mt-3.5 flex flex-wrap gap-2.5">
            {members.map((m) => {
              const selected = m.slug === activeMember?.slug;
              return (
                <button
                  key={m.slug}
                  type="button"
                  onClick={() => selectMember(m.slug)}
                  className={`flex items-center gap-2.5 rounded-2xl border px-4 py-2.5 text-left transition-all ${
                    selected
                      ? "border-[var(--accent-amber)] bg-[#fdf6ea] shadow-sm ring-1 ring-[var(--accent-amber)]"
                      : "border-[var(--border-warm)] bg-[var(--bg-cream)] hover:border-[var(--accent-amber)]"
                  }`}
                >
                  <span
                    className="flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold text-white"
                    style={{ backgroundColor: m.avatar_color || "#C78637" }}
                  >
                    {m.display_name_th.slice(0, 2)}
                  </span>
                  <div>
                    <p className="text-sm font-semibold text-[var(--ink-charcoal)]">
                      {m.display_name_th}
                    </p>
                    <p className="text-[11px] text-[var(--ink-umber)]">
                      {m.birth_order_label || (m.relation_type === "grandchild" ? "หลาน" : "ลูก")}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Parent Cards */}
        <section className="grid grid-cols-1 gap-7 md:grid-cols-2">
          {ordered.map((parent, idx) => {
            const portrait = resolveMediaUrl(parent.portrait_url);
            const isMother = parent.role === "mother";
            const memberParam = activeMember ? `&member=${encodeURIComponent(activeMember.slug)}` : "";
            return (
              <motion.div
                key={parent.role}
                initial={{ opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: idx * 0.1 }}
                className="group relative flex flex-col justify-between overflow-hidden rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6 shadow-[0_14px_40px_-22px_rgba(36,30,25,0.22)] transition-transform duration-300 hover:-translate-y-1 sm:p-8"
              >
                <div className="space-y-5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--bg-linen)] px-3 py-1 text-xs font-medium text-[var(--accent-honey)]">
                      <Sparkles className="h-3.5 w-3.5" />
                      {isMother ? "อ้อมกอดของแม่" : "กำลังใจของพ่อ"}
                    </span>
                    <span className="text-xs font-medium text-[var(--accent-sage)]">
                      ● ออนไลน์อยู่บ้าน
                    </span>
                  </div>

                  <div className="relative aspect-[4/3] w-full overflow-hidden rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-linen)]">
                    {portrait ? (
                      <img
                        src={portrait}
                        alt={parent.display_name_th}
                        className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
                      />
                    ) : (
                      <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-gradient-to-b from-[#f5ede0] to-[#e9dbc5] px-6 text-center">
                        <div className="flex h-24 w-24 items-center justify-center rounded-full border-2 border-[#d4ae79] bg-[#fffaf2] font-display text-4xl font-semibold text-[var(--accent-honey)] shadow-sm">
                          {parent.nickname_th || parent.self_pronoun}
                        </div>
                        <p className="text-xs text-[var(--ink-umber)]">
                          อัปโหลดรูปและคลิปวิดีโอได้ที่หน้าตั้งค่าผู้ปกครอง
                        </p>
                      </div>
                    )}
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-baseline gap-2.5">
                      <h2 className="font-display text-3xl font-bold text-[var(--ink-charcoal)]">
                        {parent.display_name_th}
                      </h2>
                      {parent.nickname_th && (
                        <span className="text-base text-[var(--ink-umber)]">
                          ({parent.nickname_th})
                        </span>
                      )}
                    </div>
                    <p className="text-base leading-relaxed text-[var(--ink-umber)]">
                      “ว่าไง{activeMember?.display_name_th || "ลูก"} {parent.greeting_th}”
                    </p>
                  </div>
                </div>

                <div className="mt-7 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <Link
                    href={`/call/${parent.role}?mode=video${memberParam}`}
                    className="flex items-center justify-center gap-2.5 rounded-2xl bg-[var(--accent-amber)] px-5 py-3.5 text-base font-semibold text-[#fffdf9] shadow-sm transition-colors hover:bg-[var(--accent-honey)] active:scale-[0.99]"
                  >
                    <Video className="h-5 w-5" />
                    <span>วิดีโอคอล</span>
                  </Link>
                  <Link
                    href={`/call/${parent.role}?mode=voice${memberParam}`}
                    className="flex items-center justify-center gap-2.5 rounded-2xl border border-[var(--accent-amber)] bg-[var(--bg-cream)] px-5 py-3.5 text-base font-semibold text-[var(--accent-honey)] transition-colors hover:bg-[#f6ead8] active:scale-[0.99]"
                  >
                    <Phone className="h-5 w-5" />
                    <span>โทรด้วยเสียง</span>
                  </Link>
                </div>
              </motion.div>
            );
          })}
        </section>

        <footer className="flex flex-col items-center justify-between gap-4 border-t border-[var(--border-warm)] pt-6 text-sm text-[var(--ink-umber)] sm:flex-row">
          <p>สายใย (SaiYai) by Klongchu — เพราะความรักของพ่อแม่อยู่ข้างลูกตลอดไป</p>
          <Link
            href="/admin"
            className="inline-flex items-center gap-2 rounded-full border border-[var(--border-warm)] bg-[var(--bg-linen)] px-4 py-2 text-xs font-medium text-[var(--ink-umber)] transition-colors hover:border-[var(--accent-amber)] hover:text-[var(--ink-charcoal)]"
          >
            <Settings className="h-3.5 w-3.5" />
            <span>ตั้งค่าสำหรับผู้ปกครอง (Admin Studio)</span>
          </Link>
        </footer>
      </div>
    </main>
  );
}
