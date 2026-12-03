"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  Download,
  FileUp,
  FolderSync,
  Plus,
  Save,
  Trash2,
} from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  apiFetch,
  CoreMemoryItem,
  EpisodicMemoryItem,
  FamilyMember,
  ObsidianStatus,
  ObsidianSyncResult,
  ParentProfile,
} from "@/lib/api";

function MemoriesStudioContent({ token }: { token: string }) {
  const [tab, setTab] = useState<"core" | "episodic" | "obsidian">("core");
  const [coreList, setCoreList] = useState<CoreMemoryItem[]>([]);
  const [episodicList, setEpisodicList] = useState<EpisodicMemoryItem[]>([]);
  const [members, setMembers] = useState<FamilyMember[]>([]);
  const [profiles, setProfiles] = useState<ParentProfile[]>([]);
  const [filterOwner, setFilterOwner] = useState<string>("");
  const [filterMember, setFilterMember] = useState<string>("");

  const [title, setTitle] = useState("");
  const [contentTh, setContentTh] = useState("");
  const [memoryType, setMemoryType] = useState("biography");
  const [parentOwner, setParentOwner] = useState("shared");
  const [targetMember, setTargetMember] = useState("all");
  const [occurredYear, setOccurredYear] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  // Obsidian Vault state
  const [obsidianStatus, setObsidianStatus] = useState<ObsidianStatus | null>(null);
  const [vaultPath, setVaultPath] = useState("");
  const [coreSubfolder, setCoreSubfolder] = useState("");
  const [episodicSubfolder, setEpisodicSubfolder] = useState("Klongchu-Call-Journals");
  const [writeEpisodicNotes, setWriteEpisodicNotes] = useState(true);
  const [obsidianBusy, setObsidianBusy] = useState(false);

  const loadMemories = useCallback(async () => {
    const params = new URLSearchParams();
    if (filterOwner) params.set("parent_owner", filterOwner);
    if (filterMember) params.set("target_member", filterMember);
    const query = params.toString() ? `?${params.toString()}` : "";
    const [core, ep, obs, memRows, profileRows] = await Promise.all([
      apiFetch<CoreMemoryItem[]>(`/memories/core${query}`),
      apiFetch<EpisodicMemoryItem[]>("/memories/episodic"),
      apiFetch<ObsidianStatus>("/obsidian/status"),
      apiFetch<FamilyMember[]>("/members"),
      apiFetch<ParentProfile[]>("/profiles"),
    ]);
    setCoreList(core);
    setEpisodicList(ep);
    setObsidianStatus(obs);
    setMembers(memRows);
    setProfiles(profileRows);
    setVaultPath(obs.config.vault_path);
    setCoreSubfolder(obs.config.core_subfolder);
    setEpisodicSubfolder(obs.config.episodic_subfolder);
    setWriteEpisodicNotes(obs.config.write_episodic_notes);
  }, [filterOwner, filterMember]);

  useEffect(() => {
    void loadMemories();
  }, [loadMemories]);

  const handleAddCore = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!contentTh.trim()) return;
    setStatusMsg("");
    await apiFetch(
      "/memories/core",
      {
        method: "POST",
        body: JSON.stringify({
          title,
          content_th: contentTh,
          memory_type: memoryType,
          parent_owner: parentOwner,
          target_member: targetMember,
          occurred_year: occurredYear,
        }),
      },
      token
    );
    setTitle("");
    setContentTh("");
    setOccurredYear("");
    setStatusMsg("บันทึกความทรงจำครอบครัวลง Qdrant แล้ว");
    await loadMemories();
  };

  const handleUploadMd = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    form.append("default_parent_owner", parentOwner);
    form.append("default_memory_type", memoryType);
    const res = await apiFetch<{ imported_count: number }>(
      "/memories/core/upload",
      { method: "POST", body: form },
      token
    );
    setStatusMsg(`นำเข้าไฟล์สำเร็จ ${res.imported_count} หัวข้อ`);
    e.target.value = "";
    await loadMemories();
  };

  const deleteCore = async (id: string) => {
    await apiFetch(`/memories/core/${id}`, { method: "DELETE" }, token);
    await loadMemories();
  };

  const toggleResolved = async (item: EpisodicMemoryItem) => {
    await apiFetch(
      `/memories/episodic/${item.id}`,
      {
        method: "PATCH",
        body: JSON.stringify({ is_resolved: !item.is_resolved }),
      },
      token
    );
    await loadMemories();
  };

  const deleteEpisodic = async (id: string) => {
    await apiFetch(`/memories/episodic/${id}`, { method: "DELETE" }, token);
    await loadMemories();
  };

  const saveObsidianConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setObsidianBusy(true);
    setStatusMsg("");
    try {
      const updated = await apiFetch<ObsidianStatus>(
        "/obsidian/config",
        {
          method: "PUT",
          body: JSON.stringify({
            vault_path: vaultPath,
            core_subfolder: coreSubfolder,
            episodic_subfolder: episodicSubfolder,
            write_episodic_notes: writeEpisodicNotes,
          }),
        },
        token
      );
      setObsidianStatus(updated);
      setStatusMsg(`บันทึกการตั้งค่า Obsidian แล้ว (${updated.detail})`);
    } catch (err) {
      setStatusMsg(`บันทึกไม่สำเร็จ: ${String(err)}`);
    } finally {
      setObsidianBusy(false);
    }
  };

  const runObsidianSync = async () => {
    setObsidianBusy(true);
    setStatusMsg("");
    try {
      const res = await apiFetch<ObsidianSyncResult>(
        "/obsidian/sync",
        { method: "POST" },
        token
      );
      await loadMemories();
      setStatusMsg(
        `ซิงก์ Obsidian สำเร็จ: อ่าน ${res.files_scanned} ไฟล์ | อัปเดต ${res.chunks_upserted} ชิ้น | ไม่เปลี่ยน ${res.chunks_unchanged} ชิ้น | ลบ ${res.chunks_deleted} ชิ้น (${res.duration_ms} ms)`
      );
    } catch (err) {
      setStatusMsg(`ซิงก์ Obsidian ไม่สำเร็จ: ${String(err)}`);
    } finally {
      setObsidianBusy(false);
    }
  };

  const exportEpisodicToObsidian = async () => {
    setObsidianBusy(true);
    setStatusMsg("");
    try {
      const res = await apiFetch<{ exported_count: number; folder: string }>(
        "/obsidian/export-episodic",
        { method: "POST" },
        token
      );
      setStatusMsg(
        `ส่งออกบันทึกคุยสาย ${res.exported_count} ไฟล์ ไปยัง ${res.folder} แล้ว`
      );
    } catch (err) {
      setStatusMsg(`ส่งออกไม่สำเร็จ: ${String(err)}`);
    } finally {
      setObsidianBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">คลังความจำครอบครัว (Family RAG)</h1>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            จัดการความทรงจำถาวร สรุปหลังคุยสาย และซิงก์สองทางกับ Obsidian Vault
          </p>
        </div>

        <div className="flex flex-wrap rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-1">
          <button
            type="button"
            onClick={() => setTab("core")}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === "core"
                ? "bg-[var(--accent-amber)] text-white"
                : "text-[var(--ink-umber)]"
            }`}
          >
            ความจำถาวร ({coreList.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("episodic")}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === "episodic"
                ? "bg-[var(--accent-amber)] text-white"
                : "text-[var(--ink-umber)]"
            }`}
          >
            ความจำหลังคุยสาย ({episodicList.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("obsidian")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium ${
              tab === "obsidian"
                ? "bg-[var(--accent-amber)] text-white"
                : "text-[var(--ink-umber)]"
            }`}
          >
            <BookOpen className="h-4 w-4" />
            Obsidian Vault
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-2xl border border-[var(--accent-sage)]/40 bg-[#edf6f0] px-4 py-3 text-sm text-[var(--accent-sage)]">
          {statusMsg}
        </div>
      )}

      {tab === "core" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <form
            onSubmit={handleAddCore}
            className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6 lg:col-span-1"
          >
            <h2 className="font-display text-xl font-bold">เพิ่มความทรงจำใหม่</h2>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="หัวข้อสั้นๆ เช่น ทริปเชียงใหม่"
              className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3.5 py-2.5 text-sm"
            />
            <div className="grid grid-cols-2 gap-2">
              <select
                value={parentOwner}
                onChange={(e) => setParentOwner(e.target.value)}
                className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              >
                <option value="shared">ความจำร่วม (ทั้งบ้าน)</option>
                {profiles.map((p) => (
                  <option key={p.role} value={p.role}>
                    เฉพาะ: {p.display_name_th}
                    {p.nickname_th ? ` (${p.nickname_th})` : ""}
                  </option>
                ))}
              </select>
              <select
                value={memoryType}
                onChange={(e) => setMemoryType(e.target.value)}
                className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              >
                <option value="biography">ประวัติครอบครัว</option>
                <option value="childhood_story">เรื่องวัยเด็ก/นิทาน</option>
                <option value="family_trip">ทริปท่องเที่ยว</option>
                <option value="health_allergy">สุขภาพ/แพ้อาหาร</option>
                <option value="life_lesson">คำสอน</option>
                <option value="inside_joke">มุกตลกประจำบ้าน</option>
              </select>
            </div>
            <select
              value={targetMember}
              onChange={(e) => setTargetMember(e.target.value)}
              className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
            >
              <option value="all">เรื่องของทั้งบ้าน (ลูกหลานทุกคน)</option>
              {members.map((m) => (
                <option key={m.slug} value={m.slug}>
                  เฉพาะ: {m.display_name_th} ({m.slug})
                </option>
              ))}
            </select>
            <input
              type="text"
              value={occurredYear}
              onChange={(e) => setOccurredYear(e.target.value)}
              placeholder="ปีที่เกิดเหตุการณ์ (เช่น 2024)"
              className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3.5 py-2 text-sm"
            />
            <textarea
              rows={4}
              value={contentTh}
              onChange={(e) => setContentTh(e.target.value)}
              placeholder="เล่าความทรงจำรายละเอียดเป็นภาษาไทย..."
              className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3.5 py-2.5 text-sm"
              required
            />
            <button
              type="submit"
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--accent-amber)] py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-honey)]"
            >
              <Plus className="h-4 w-4" />
              บันทึกความทรงจำ
            </button>

            <div className="border-t border-[var(--border-warm)] pt-4">
              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--accent-amber)] bg-[#fdf6ea] py-2.5 text-xs font-medium text-[var(--accent-honey)] hover:bg-[#f9ebd4]">
                <FileUp className="h-4 w-4" />
                <span>อัปโหลดไฟล์ .md / .txt แยก Chunk อัตโนมัติ</span>
                <input
                  type="file"
                  accept=".md,.txt"
                  onChange={handleUploadMd}
                  className="hidden"
                />
              </label>
            </div>
          </form>

          <div className="space-y-3 lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-medium text-[var(--ink-umber)]">
                กรองความทรงจำ:
              </span>
              <div className="flex gap-2">
                <select
                  value={filterOwner}
                  onChange={(e) => setFilterOwner(e.target.value)}
                  className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-3 py-1.5 text-sm"
                >
                  <option value="">เจ้าของ: ทั้งหมด</option>
                  <option value="shared">ร่วมกัน (shared)</option>
                  {profiles.map((p) => (
                    <option key={p.role} value={p.role}>
                      {p.display_name_th}
                      {p.nickname_th ? ` (${p.nickname_th})` : ""}
                    </option>
                  ))}
                </select>
                <select
                  value={filterMember}
                  onChange={(e) => setFilterMember(e.target.value)}
                  className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-3 py-1.5 text-sm"
                >
                  <option value="">ลูกหลาน: ทุกคน</option>
                  <option value="all">ทั้งบ้าน (all)</option>
                  {members.map((m) => (
                    <option key={m.slug} value={m.slug}>
                      {m.display_name_th}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {coreList.length === 0 ? (
              <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-8 text-center text-sm text-[var(--ink-umber)]">
                ยังไม่มีความจำถาวร ลองเพิ่มข้อมูลหรือเชื่อมต่อ Obsidian Vault
              </div>
            ) : (
              coreList.map((item) => (
                <div
                  key={item.id}
                  className="flex items-start justify-between gap-4 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-4"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {item.title && <span className="font-semibold">{item.title}</span>}
                      <span className="rounded-full bg-[var(--bg-linen)] px-2.5 py-0.5 text-xs text-[var(--accent-honey)]">
                        {item.parent_owner === "shared"
                          ? "shared"
                          : profiles.find((p) => p.role === item.parent_owner)?.display_name_th ||
                            item.parent_owner}
                      </span>
                      <span className="rounded-full bg-[#eef2ec] px-2.5 py-0.5 text-xs text-[var(--accent-sage)]">
                        {item.memory_type}
                      </span>
                      {item.target_member && item.target_member !== "all" && (
                        <span className="rounded-full bg-[#fdf5e8] px-2.5 py-0.5 text-xs font-medium text-[var(--accent-honey)]">
                          @{item.target_member}
                        </span>
                      )}
                      {item.source === "obsidian" && (
                        <span
                          title={item.source_path}
                          className="rounded-full bg-[#f3ecfa] px-2.5 py-0.5 text-xs font-medium text-[#6c4ba3]"
                        >
                          Obsidian
                        </span>
                      )}
                    </div>
                    <p className="text-sm leading-relaxed text-[var(--ink-umber)]">
                      {item.content_th}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => deleteCore(item.id)}
                    className="rounded-lg p-2 text-[var(--ink-umber)] hover:bg-[#fdf1ed] hover:text-[var(--accent-terracotta)]"
                    title="ลบความจำนี้"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "episodic" && (
        <div className="space-y-3">
          {episodicList.length === 0 ? (
            <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-8 text-center text-sm text-[var(--ink-umber)]">
              ยังไม่มีบันทึกหลังวางสาย เมื่อจบการคุย Video Call ระบบจะสรุปความจำให้ที่นี่อัตโนมัติ
            </div>
          ) : (
            episodicList.map((ep) => (
              <div
                key={ep.id}
                className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-5"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="rounded-full bg-[var(--bg-linen)] px-2.5 py-0.5 font-medium">
                      โทรหา: {ep.called_parent === "father" ? "คุณพ่อ" : "คุณแม่"}
                    </span>
                    {ep.caller_member_name && (
                      <span className="rounded-full bg-[#f5e8d2] px-2.5 py-0.5 font-medium text-[var(--accent-honey)]">
                        ผู้โทร: {ep.caller_member_name}
                      </span>
                    )}
                    <span className="rounded-full bg-[#fdf6ea] px-2.5 py-0.5 text-[var(--accent-honey)]">
                      อารมณ์ลูก: {ep.child_mood}
                    </span>
                    <span className="text-[var(--ink-umber)]">{ep.timestamp.slice(0, 16)}</span>
                  </div>
                  <p className="text-sm text-[var(--ink-charcoal)]">{ep.summary_th}</p>
                  {ep.follow_up_topic && (
                    <p className="text-xs text-[var(--accent-honey)]">
                      ประเด็นติดตามต่อ: {ep.follow_up_topic}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleResolved(ep)}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium ${
                      ep.is_resolved
                        ? "bg-[#edf6f0] text-[var(--accent-sage)]"
                        : "border border-[var(--border-warm)] text-[var(--ink-umber)]"
                    }`}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {ep.is_resolved ? "ติดตามเรียบร้อยแล้ว" : "ทำเครื่องหมายว่าติดตามแล้ว"}
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteEpisodic(ep.id)}
                    className="rounded-lg p-2 text-[var(--ink-umber)] hover:text-[var(--accent-terracotta)]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "obsidian" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <form
            onSubmit={saveObsidianConfig}
            className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6 lg:col-span-2"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-xl font-bold">
                เชื่อมต่อ Obsidian Vault (Two-Way Sync)
              </h2>
              <span
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  obsidianStatus?.vault_exists
                    ? "bg-[#edf6f0] text-[var(--accent-sage)]"
                    : "bg-[#fdf5e8] text-[var(--accent-honey)]"
                }`}
              >
                {obsidianStatus?.detail || "กำลังตรวจสอบ..."}
              </span>
            </div>

            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">
                ที่อยู่โฟลเดอร์ Obsidian Vault ในเครื่อง
              </label>
              <input
                type="text"
                value={vaultPath}
                onChange={(e) => setVaultPath(e.target.value)}
                placeholder="เช่น D:\Obsidian\FamilyVault"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3.5 py-2.5 text-sm"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="text-xs font-medium text-[var(--ink-umber)]">
                  โฟลเดอร์ความจำครอบครัว (เว้นว่าง = สแกนทั้ง Vault)
                </label>
                <input
                  type="text"
                  value={coreSubfolder}
                  onChange={(e) => setCoreSubfolder(e.target.value)}
                  placeholder="เช่น FamilyMemories"
                  className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-[var(--ink-umber)]">
                  โฟลเดอร์บันทึกหลังวางสาย (Diary Export)
                </label>
                <input
                  type="text"
                  value={episodicSubfolder}
                  onChange={(e) => setEpisodicSubfolder(e.target.value)}
                  placeholder="Klongchu-Call-Journals"
                  className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3.5 py-2 text-sm"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-sm text-[var(--ink-charcoal)]">
              <input
                type="checkbox"
                checked={writeEpisodicNotes}
                onChange={(e) => setWriteEpisodicNotes(e.target.checked)}
                className="h-4 w-4 accent-[var(--accent-amber)]"
              />
              เขียนสรุปบทสนทนาหลังวางสายลง Obsidian อัตโนมัติ
            </label>

            <div className="flex flex-wrap gap-3 pt-2">
              <button
                type="submit"
                disabled={obsidianBusy}
                className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-amber)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-honey)] disabled:opacity-50"
              >
                <Save className="h-4 w-4" />
                บันทึกการตั้งค่า
              </button>
              <button
                type="button"
                disabled={obsidianBusy || !obsidianStatus?.vault_exists}
                onClick={runObsidianSync}
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--accent-amber)] bg-[#fdf6ea] px-5 py-2.5 text-sm font-semibold text-[var(--accent-honey)] hover:bg-[#f9ebd4] disabled:opacity-50"
              >
                <FolderSync className="h-4 w-4" />
                ซิงก์โน้ตจาก Obsidian เข้า RAG
              </button>
              <button
                type="button"
                disabled={obsidianBusy || !obsidianStatus?.vault_exists}
                onClick={exportEpisodicToObsidian}
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-4 py-2.5 text-sm font-medium hover:border-[var(--accent-amber)] disabled:opacity-50"
              >
                <Download className="h-4 w-4" />
                ส่งออกบันทึกคุยสายทั้งหมด
              </button>
            </div>
          </form>

          <div className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
            <h3 className="font-display text-lg font-bold">รูปแบบโน้ตที่แนะนำใน Obsidian</h3>
            <div className="grid grid-cols-2 gap-3 text-center">
              <div className="rounded-2xl bg-[var(--bg-linen)] p-3">
                <p className="text-xs text-[var(--ink-umber)]">ไฟล์ใน Vault</p>
                <p className="mt-1 text-2xl font-bold">
                  {obsidianStatus?.markdown_files_count ?? 0}
                </p>
              </div>
              <div className="rounded-2xl bg-[var(--bg-linen)] p-3">
                <p className="text-xs text-[var(--ink-umber)]">Chunks ใน Qdrant</p>
                <p className="mt-1 text-2xl font-bold">
                  {obsidianStatus?.synced_chunks_count ?? 0}
                </p>
              </div>
            </div>
            <pre className="overflow-x-auto rounded-2xl bg-[#272019] p-4 text-xs leading-relaxed text-[#f4eadb]">
{`---
title: ทริปเชียงใหม่ครั้งแรก
parent_owner: shared
memory_type: family_trip
occurred_year: "2024"
tags: [trip, family]
---

## เช้าที่แม่ริม
ตอนเช้าไปดูหมอกกับ [[คุณพ่อ]]`}
            </pre>
            <p className="text-xs leading-relaxed text-[var(--ink-umber)]">
              รองรับ YAML Frontmatter, แท็กภาษาไทย/อังกฤษ (`#แม่`, `#สุขภาพ`) และแปลง
              `[[Wikilinks]]` ให้อัตโนมัติก่อนส่งเข้า Qdrant และ TTS
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AdminMemoriesPage() {
  return <AdminShell>{(token) => <MemoriesStudioContent token={token} />}</AdminShell>;
}
