"use client";

import { useCallback, useEffect, useState } from "react";
import { Copy, Plus, Save, Trash2, Upload, Users, Volume2 } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  API_URL,
  apiFetch,
  FamilyMember,
  ParentProfile,
  ParentRole,
  resolveMediaUrl,
} from "@/lib/api";

function ProfilesCalibrationContent({ token }: { token: string }) {
  const [role, setRole] = useState<ParentRole>("mother");
  const [profile, setProfile] = useState<ParentProfile | null>(null);
  const [members, setMembers] = useState<FamilyMember[]>([]);
  const [newName, setNewName] = useState("");
  const [newRelation, setNewRelation] = useState<"child" | "grandchild">("grandchild");
  const [newOrder, setNewOrder] = useState("");
  const [newFatherPronoun, setNewFatherPronoun] = useState("");
  const [newMotherPronoun, setNewMotherPronoun] = useState("");
  const [catchphraseInput, setCatchphraseInput] = useState("");
  const [testPhrase, setTestPhrase] = useState(
    "สวัสดีจ้ะลูก วันนี้เป็นยังไงบ้าง พ่อกับแม่คิดถึงนะ"
  );
  const [statusMsg, setStatusMsg] = useState("");

  const loadProfile = useCallback(async (targetRole: ParentRole) => {
    const [data, memberRows] = await Promise.all([
      apiFetch<ParentProfile>(`/profiles/${targetRole}`),
      apiFetch<FamilyMember[]>("/members"),
    ]);
    setProfile(data);
    setMembers(memberRows);
    setCatchphraseInput((data.catchphrases || []).join(", "));
  }, []);

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    await apiFetch(
      "/members",
      {
        method: "POST",
        body: JSON.stringify({
          display_name_th: newName.trim(),
          relation_type: newRelation,
          birth_order_label: newOrder.trim() || (newRelation === "grandchild" ? "หลาน" : "ลูก"),
          father_self_pronoun_override: newFatherPronoun.trim(),
          mother_self_pronoun_override: newMotherPronoun.trim(),
        }),
      },
      token
    );
    setNewName("");
    setNewOrder("");
    setNewFatherPronoun("");
    setNewMotherPronoun("");
    setStatusMsg("เพิ่มสมาชิกลูก/หลานเรียบร้อยแล้ว");
    await loadProfile(role);
  };

  const handleDeleteMember = async (slug: string) => {
    await apiFetch(`/members/${slug}`, { method: "DELETE" }, token);
    await loadProfile(role);
  };

  const copyPersonalLink = async (slug: string, name: string) => {
    const url = `${window.location.origin}/?member=${encodeURIComponent(slug)}`;
    await navigator.clipboard.writeText(url);
    setStatusMsg(`คัดลอกลิงก์ประจำตัวของ ${name} แล้ว (${url})`);
  };

  useEffect(() => {
    void loadProfile(role);
  }, [role, loadProfile]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profile) return;
    setStatusMsg("");
    const updated = await apiFetch<ParentProfile>(
      `/profiles/${role}`,
      {
        method: "PUT",
        body: JSON.stringify({
          display_name_th: profile.display_name_th,
          nickname_th: profile.nickname_th,
          child_name: profile.child_name,
          self_pronoun: profile.self_pronoun,
          child_pronoun: profile.child_pronoun,
          personality_prompt: profile.personality_prompt,
          catchphrases: catchphraseInput
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          greeting_th: profile.greeting_th,
          voice_clone_id_cloud: profile.voice_clone_id_cloud,
          voice_ref_text_local: profile.voice_ref_text_local,
          voice_speed: profile.voice_speed,
          avatar_id_cloud: profile.avatar_id_cloud,
        }),
      },
      token
    );
    setProfile(updated);
    setStatusMsg("บันทึกข้อมูลบุคลิกและการตั้งค่าเสียง/ใบหน้าเรียบร้อยแล้ว");
  };

  const handleUpload = async (
    endpoint: "upload-voice" | "upload-video" | "upload-portrait",
    file: File | undefined
  ) => {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await apiFetch(`/profiles/${role}/${endpoint}`, { method: "POST", body: form }, token);
    await loadProfile(role);
    setStatusMsg(`อัปโหลดไฟล์ (${endpoint}) สำเร็จ`);
  };

  const handleTestTts = async () => {
    setStatusMsg("");
    const res = await fetch(`${API_URL}/api/v1/profiles/${role}/test-tts`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Admin-Token": token,
      },
      body: JSON.stringify({ text: testPhrase }),
    });
    if (!res.ok) {
      setStatusMsg("ยังไม่สามารถทดสอบเสียงได้ (กรุณาตั้งค่า ElevenLabs Key หรือเปิด F5-TTS Local)");
      return;
    }
    const buf = await res.arrayBuffer();
    const int16 = new Int16Array(buf);
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;
    const ctx = new AudioContext({ sampleRate: 24000 });
    const audioBuf = ctx.createBuffer(1, float32.length, 24000);
    audioBuf.copyToChannel(float32, 0);
    const src = ctx.createBufferSource();
    src.buffer = audioBuf;
    src.connect(ctx.destination);
    src.start();
  };

  if (!profile) {
    return <p className="text-sm text-[var(--ink-umber)]">กำลังโหลดโปรไฟล์...</p>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">โปรไฟล์พ่อแม่ & การปรับเทียบสื่อ</h1>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            กำหนดสรรพนาม บุคลิกภาพ คำติดปาก และอัปโหลดเสียง/คลิปวิดีโอต้นฉบับ
          </p>
        </div>

        <div className="flex rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-1">
          {(["mother", "father"] as ParentRole[]).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRole(r)}
              className={`rounded-xl px-5 py-2 text-sm font-medium ${
                role === r ? "bg-[var(--accent-amber)] text-white" : "text-[var(--ink-umber)]"
              }`}
            >
              {r === "mother" ? "คุณแม่" : "คุณพ่อ"}
            </button>
          ))}
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-2xl border border-[var(--accent-amber)]/40 bg-[#fdf5e8] px-4 py-3 text-sm text-[var(--accent-honey)]">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <form
          onSubmit={handleSave}
          className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6 lg:col-span-2"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">ชื่อที่แสดง</label>
              <input
                value={profile.display_name_th}
                onChange={(e) => setProfile({ ...profile, display_name_th: e.target.value })}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">คำเรียกแทนตัว</label>
              <input
                value={profile.self_pronoun}
                onChange={(e) => setProfile({ ...profile, self_pronoun: e.target.value })}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">ชื่อเล่นลูก</label>
              <input
                value={profile.child_name}
                onChange={(e) => setProfile({ ...profile, child_name: e.target.value })}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-medium text-[var(--ink-umber)]">ประโยคทักทายเมื่อรับสาย</label>
            <input
              value={profile.greeting_th}
              onChange={(e) => setProfile({ ...profile, greeting_th: e.target.value })}
              className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-[var(--ink-umber)]">นิสัยและน้ำเสียง (Persona)</label>
            <textarea
              rows={3}
              value={profile.personality_prompt}
              onChange={(e) => setProfile({ ...profile, personality_prompt: e.target.value })}
              className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-[var(--ink-umber)]">
              คำติดปากที่ใช้บ่อย (คั่นด้วยเครื่องหมายจุลภาค ,)
            </label>
            <input
              value={catchphraseInput}
              onChange={(e) => setCatchphraseInput(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">
                ElevenLabs Voice ID (Cloud)
              </label>
              <input
                value={profile.voice_clone_id_cloud}
                onChange={(e) => setProfile({ ...profile, voice_clone_id_cloud: e.target.value })}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">
                Simli / HeyGen Avatar ID
              </label>
              <input
                value={profile.avatar_id_cloud}
                onChange={(e) => setProfile({ ...profile, avatar_id_cloud: e.target.value })}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">
                ความเร็วเสียง ({profile.voice_speed}x)
              </label>
              <input
                type="range"
                min="0.75"
                max="1.2"
                step="0.05"
                value={profile.voice_speed}
                onChange={(e) =>
                  setProfile({ ...profile, voice_speed: parseFloat(e.target.value) })
                }
                className="mt-3 w-full accent-[var(--accent-amber)]"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-medium text-[var(--ink-umber)]">
              ข้อความถอดเสียงอ้างอิงสำหรับ F5-TTS Local
            </label>
            <input
              value={profile.voice_ref_text_local}
              onChange={(e) => setProfile({ ...profile, voice_ref_text_local: e.target.value })}
              placeholder="คำพูดที่ตรงกับไฟล์เสียง voice_ref.wav"
              className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
            />
          </div>

          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-amber)] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-honey)]"
          >
            <Save className="h-4 w-4" />
            บันทึกโปรไฟล์
          </button>
        </form>

        {/* Media Calibration Sidebar */}
        <div className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
          <h2 className="font-display text-xl font-bold">สื่อต้นฉบับ & ทดสอบเสียง</h2>

          <div className="space-y-3">
            <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-4 py-3 text-sm hover:border-[var(--accent-amber)]">
              <span>อัปโหลดรูปภาพหน้าปก</span>
              <Upload className="h-4 w-4 text-[var(--accent-amber)]" />
              <input
                type="file"
                accept="image/*"
                onChange={(e) => void handleUpload("upload-portrait", e.target.files?.[0])}
                className="hidden"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-4 py-3 text-sm hover:border-[var(--accent-amber)]">
              <span>อัปโหลดเสียงอ้างอิง (.wav)</span>
              <Upload className="h-4 w-4 text-[var(--accent-amber)]" />
              <input
                type="file"
                accept="audio/*"
                onChange={(e) => void handleUpload("upload-voice", e.target.files?.[0])}
                className="hidden"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-4 py-3 text-sm hover:border-[var(--accent-amber)]">
              <span>อัปโหลดคลิป Idle Loop (.mp4)</span>
              <Upload className="h-4 w-4 text-[var(--accent-amber)]" />
              <input
                type="file"
                accept="video/mp4,video/*"
                onChange={(e) => void handleUpload("upload-video", e.target.files?.[0])}
                className="hidden"
              />
            </label>
          </div>

          {profile.idle_video_url && (
            <video
              src={resolveMediaUrl(profile.idle_video_url)}
              autoPlay
              loop
              muted
              playsInline
              className="aspect-video w-full rounded-2xl border border-[var(--border-warm)] object-cover"
            />
          )}

          <div className="border-t border-[var(--border-warm)] pt-4 space-y-2">
            <label className="text-xs font-medium text-[var(--ink-umber)]">ทดลองฟังเสียงพูดภาษาไทย</label>
            <textarea
              rows={2}
              value={testPhrase}
              onChange={(e) => setTestPhrase(e.target.value)}
              className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-xs"
            />
            <button
              type="button"
              onClick={handleTestTts}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-[var(--accent-amber)] bg-[#fdf6ea] py-2 text-xs font-semibold text-[var(--accent-honey)] hover:bg-[#f9ebd4]"
            >
              <Volume2 className="h-4 w-4" />
              ทดลองสังเคราะห์เสียง (Test TTS)
            </button>
          </div>
        </div>
      </div>

      {/* Family Members Management: ลูก & หลาน */}
      <section className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
        <div className="flex items-center gap-2">
          <Users className="h-5 w-5 text-[var(--accent-amber)]" />
          <h2 className="font-display text-2xl font-bold">สมาชิกในบ้าน (ลูกและหลาน)</h2>
        </div>
        <p className="mt-1 text-sm text-[var(--ink-umber)]">
          คัดลอกลิงก์ประจำตัวส่งให้ลูก/หลานแต่ละคน หรือกำหนดสรรพนามสำหรับหลาน (เช่น คุณตา/คุณยาย หรือ คุณปู่/คุณย่า)
        </p>

        <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-2.5 lg:col-span-2">
            {members.map((m) => (
              <div
                key={m.slug}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-4 py-3"
              >
                <div className="flex items-center gap-3">
                  <span
                    className="flex h-9 w-9 items-center justify-center rounded-full text-xs font-bold text-white"
                    style={{ backgroundColor: m.avatar_color || "#C78637" }}
                  >
                    {m.display_name_th.slice(0, 2)}
                  </span>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">{m.display_name_th}</span>
                      <span className="rounded-full bg-[var(--bg-linen)] px-2 py-0.5 text-[11px] text-[var(--accent-honey)]">
                        {m.birth_order_label || (m.relation_type === "grandchild" ? "หลาน" : "ลูก")}
                      </span>
                    </div>
                    {(m.father_self_pronoun_override || m.mother_self_pronoun_override) && (
                      <p className="text-xs text-[var(--ink-umber)]">
                        สรรพนาม: {m.father_self_pronoun_override || "พ่อ"} /{" "}
                        {m.mother_self_pronoun_override || "แม่"}
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void copyPersonalLink(m.slug, m.display_name_th)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs font-medium hover:border-[var(--accent-amber)]"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    คัดลอกลิงก์ (?member={m.slug})
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteMember(m.slug)}
                    className="rounded-lg p-1.5 text-[var(--ink-umber)] hover:text-[var(--accent-terracotta)]"
                    title="ลบสมาชิก"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <form
            onSubmit={handleAddMember}
            className="space-y-3 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4"
          >
            <h3 className="font-semibold text-sm">เพิ่มลูกหรือหลานคนใหม่</h3>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="ชื่อเรียก เช่น น้องมิลิน"
              className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              required
            />
            <div className="grid grid-cols-2 gap-2">
              <select
                value={newRelation}
                onChange={(e) => setNewRelation(e.target.value as "child" | "grandchild")}
                className="rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              >
                <option value="child">ลูก</option>
                <option value="grandchild">หลาน</option>
              </select>
              <input
                type="text"
                value={newOrder}
                onChange={(e) => setNewOrder(e.target.value)}
                placeholder="ลำดับ (เช่น หลานคนที่ 1)"
                className="rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              />
            </div>
            {newRelation === "grandchild" && (
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={newFatherPronoun}
                  onChange={(e) => setNewFatherPronoun(e.target.value)}
                  placeholder="พ่อแทนตัว (เช่น ตา/ปู่)"
                  className="rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-xs"
                />
                <input
                  type="text"
                  value={newMotherPronoun}
                  onChange={(e) => setNewMotherPronoun(e.target.value)}
                  placeholder="แม่แทนตัว (เช่น ยาย/ย่า)"
                  className="rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-xs"
                />
              </div>
            )}
            <button
              type="submit"
              className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-[var(--accent-amber)] py-2 text-sm font-semibold text-white hover:bg-[var(--accent-honey)]"
            >
              <Plus className="h-4 w-4" />
              เพิ่มสมาชิก
            </button>
          </form>
        </div>
      </section>
    </div>
  );
}

export default function AdminProfilesPage() {
  return <AdminShell>{(token) => <ProfilesCalibrationContent token={token} />}</AdminShell>;
}
