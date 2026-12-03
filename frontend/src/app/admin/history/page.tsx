"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, History, MessageCircle, Phone, Trash2, Video } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  apiFetch,
  CallSessionDetail,
  CallSessionItem,
  FamilyMember,
  ParentProfile,
} from "@/lib/api";

function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function HistoryViewerContent({ token }: { token: string }) {
  const [calls, setCalls] = useState<CallSessionItem[]>([]);
  const [members, setMembers] = useState<FamilyMember[]>([]);
  const [profiles, setProfiles] = useState<ParentProfile[]>([]);
  const [selected, setSelected] = useState<CallSessionDetail | null>(null);
  const [filterMember, setFilterMember] = useState("");
  const [filterParent, setFilterParent] = useState("");
  const [loadingDetail, setLoadingDetail] = useState(false);

  const loadCalls = useCallback(async () => {
    const params = new URLSearchParams();
    if (filterMember) params.set("member_slug", filterMember);
    if (filterParent) params.set("parent_role", filterParent);
    const query = params.toString() ? `?${params.toString()}` : "";

    const [callRows, memberRows, profileRows] = await Promise.all([
      apiFetch<CallSessionItem[]>(`/calls${query}`),
      apiFetch<FamilyMember[]>("/members"),
      apiFetch<ParentProfile[]>("/profiles"),
    ]);
    setCalls(callRows);
    setMembers(memberRows);
    setProfiles(profileRows);
    if (callRows.length > 0 && (!selected || !callRows.some((c) => c.id === selected.id))) {
      const detail = await apiFetch<CallSessionDetail>(`/calls/${callRows[0].id}`);
      setSelected(detail);
    } else if (callRows.length === 0) {
      setSelected(null);
    }
  }, [filterMember, filterParent, selected]);

  useEffect(() => {
    void loadCalls();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterMember, filterParent]);

  const openSession = async (sessionId: string) => {
    setLoadingDetail(true);
    try {
      const detail = await apiFetch<CallSessionDetail>(`/calls/${sessionId}`);
      setSelected(detail);
    } finally {
      setLoadingDetail(false);
    }
  };

  const deleteSession = async (sessionId: string) => {
    await apiFetch(`/calls/${sessionId}`, { method: "DELETE" }, token);
    if (selected?.id === sessionId) setSelected(null);
    await loadCalls();
  };

  const getParentLabel = (roleKey: string): string => {
    const found = profiles.find((p) => p.role === roleKey);
    if (found) {
      return found.nickname_th ? `${found.display_name_th} (${found.nickname_th})` : found.display_name_th;
    }
    if (roleKey === "father") return "คุณพ่อ";
    if (roleKey === "mother") return "คุณแม่";
    return roleKey;
  };

  const downloadMarkdown = (detail: CallSessionDetail) => {
    const caller = detail.caller_member_name || "ลูก";
    const parent = getParentLabel(detail.parent_role);
    const lines = [
      `# บันทึกการสนทนา: ${caller} คุยกับ ${parent}`,
      `- วันที่: ${detail.started_at}`,
      `- โหมด: ${detail.call_mode === "voice" ? "โทรด้วยเสียง" : "วิดีโอคอล"}`,
      `- ระยะเวลา: ${formatDuration(detail.duration_seconds)}`,
      `- อารมณ์: ${detail.overall_child_mood}`,
      detail.summary_th ? `- สรุป: ${detail.summary_th}` : "",
      detail.follow_up_topic ? `- ประเด็นติดตามต่อ: ${detail.follow_up_topic}` : "",
      "",
      "## บทสนทนาทั้งหมด",
      ...detail.turns.map(
        (t) =>
          `- **${t.speaker === "child" ? caller : parent}** (${t.timestamp.slice(11, 19)}): ${t.text}${
            t.was_interrupted ? " *(ถูกพูดแทรก)*" : ""
          }`
      ),
    ].filter(Boolean);

    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `call-${detail.started_at.slice(0, 10)}-${detail.caller_member_slug || "child"}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">ประวัติการคุยทั้งหมด</h1>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            บันทึกทุกคำสนทนาระหว่างลูกหลานกับคุณพ่อคุณแม่ AI ย้อนหลัง แยกตามรายคน
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={filterMember}
            onChange={(e) => setFilterMember(e.target.value)}
            className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-3.5 py-2 text-sm"
          >
            <option value="">ลูกหลาน: ทุกคน</option>
            {members.map((m) => (
              <option key={m.slug} value={m.slug}>
                {m.display_name_th}
              </option>
            ))}
          </select>
          <select
            value={filterParent}
            onChange={(e) => setFilterParent(e.target.value)}
            className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-3.5 py-2 text-sm"
          >
            <option value="">ผู้ปกครอง &amp; ญาติ: ทุกคน</option>
            {profiles.map((p) => (
              <option key={p.role} value={p.role}>
                {p.display_name_th}
                {p.nickname_th ? ` (${p.nickname_th})` : ""}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left: Call Sessions List */}
        <div className="space-y-2.5 lg:col-span-1">
          {calls.length === 0 ? (
            <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-8 text-center text-sm text-[var(--ink-umber)]">
              <History className="mx-auto mb-2 h-8 w-8 text-[var(--accent-amber)]" />
              ยังไม่มีประวัติการคุยสาย
            </div>
          ) : (
            calls.map((c) => {
              const active = selected?.id === c.id;
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => void openSession(c.id)}
                  className={`w-full rounded-2xl border p-4 text-left transition-all ${
                    active
                      ? "border-[var(--accent-amber)] bg-[#fdf6ea] shadow-sm"
                      : "border-[var(--border-warm)] bg-[var(--bg-card)] hover:border-[var(--accent-amber)]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[var(--ink-charcoal)]">
                        {c.caller_member_name || "ลูก"} → {getParentLabel(c.parent_role)}
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full bg-[var(--bg-linen)] px-2 py-0.5 text-[11px] text-[var(--accent-honey)]">
                      {c.call_mode === "voice" ? (
                        <>
                          <Phone className="h-3 w-3" /> เสียง
                        </>
                      ) : (
                        <>
                          <Video className="h-3 w-3" /> วิดีโอ
                        </>
                      )}
                    </span>
                  </div>

                  <div className="mt-1.5 flex items-center justify-between text-xs text-[var(--ink-umber)]">
                    <span>{new Date(c.started_at).toLocaleString("th-TH")}</span>
                    <span>
                      {formatDuration(c.duration_seconds)} · {c.turn_count} ข้อความ
                    </span>
                  </div>

                  {c.summary_th && (
                    <p className="mt-2 line-clamp-2 text-xs text-[var(--ink-umber)]">
                      {c.summary_th}
                    </p>
                  )}
                </button>
              );
            })
          )}
        </div>

        {/* Right: Transcript Detail */}
        <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6 lg:col-span-2">
          {!selected ? (
            <div className="flex h-64 flex-col items-center justify-center text-sm text-[var(--ink-umber)]">
              <MessageCircle className="mb-2 h-8 w-8 text-[var(--accent-amber)]" />
              เลือกรายการคุยสายด้านซ้ายเพื่ออ่านข้อความสนทนาทั้งหมด
            </div>
          ) : loadingDetail ? (
            <p className="text-sm text-[var(--ink-umber)]">กำลังโหลดบทสนทนา...</p>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-warm)] pb-4">
                <div>
                  <h2 className="font-display text-2xl font-bold">
                    {selected.caller_member_name || "ลูก"} คุยกับ{" "}
                    {getParentLabel(selected.parent_role)}
                  </h2>
                  <p className="mt-1 text-xs text-[var(--ink-umber)]">
                    {new Date(selected.started_at).toLocaleString("th-TH")} · ระยะเวลา{" "}
                    {formatDuration(selected.duration_seconds)} · อารมณ์:{" "}
                    <strong>{selected.overall_child_mood}</strong>
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => downloadMarkdown(selected)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-1.5 text-xs font-medium hover:border-[var(--accent-amber)]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    ดาวน์โหลด .md
                  </button>
                  <button
                    type="button"
                    onClick={() => void deleteSession(selected.id)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-warm)] px-3 py-1.5 text-xs text-[var(--accent-terracotta)] hover:bg-[#fdf1ed]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    ลบ
                  </button>
                </div>
              </div>

              {(selected.summary_th || selected.follow_up_topic) && (
                <div className="rounded-2xl bg-[#fdf6ea] p-4 text-sm space-y-1">
                  {selected.summary_th && (
                    <p>
                      <strong className="text-[var(--accent-honey)]">สรุปบทสนทนา:</strong>{" "}
                      {selected.summary_th}
                    </p>
                  )}
                  {selected.follow_up_topic && (
                    <p className="text-xs text-[var(--ink-umber)]">
                      <strong>หัวข้อที่ควรถามต่อครั้งหน้า:</strong> {selected.follow_up_topic}
                    </p>
                  )}
                </div>
              )}

              {/* Chat Bubbles */}
              <div className="max-h-[480px] space-y-3 overflow-y-auto pr-1">
                {selected.turns.length === 0 ? (
                  <p className="text-sm text-[var(--ink-umber)]">ไม่มีข้อความในสายนี้</p>
                ) : (
                  selected.turns.map((t) => {
                    const isChild = t.speaker === "child";
                    return (
                      <div
                        key={t.id}
                        className={`flex flex-col ${isChild ? "items-end" : "items-start"}`}
                      >
                        <div
                          className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                            isChild
                              ? "bg-[var(--accent-amber)] text-[#fffdf9]"
                              : "border border-[var(--border-warm)] bg-[var(--bg-cream)] text-[var(--ink-charcoal)]"
                          }`}
                        >
                          <p className="mb-0.5 text-[11px] font-semibold opacity-80">
                            {isChild
                              ? selected.caller_member_name || "ลูก"
                              : getParentLabel(selected.parent_role)}
                          </p>
                          <p>{t.text}</p>
                        </div>
                        <span className="mt-1 text-[11px] text-[var(--ink-umber)]">
                          {new Date(t.timestamp).toLocaleTimeString("th-TH")}
                          {t.latency_ms > 0 && ` · ${t.latency_ms} ms`}
                          {t.was_interrupted && " · ถูกพูดแทรก"}
                        </span>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function AdminHistoryPage() {
  return <AdminShell>{(token) => <HistoryViewerContent token={token} />}</AdminShell>;
}
