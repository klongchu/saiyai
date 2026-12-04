"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Copy, Loader2, Plus, RefreshCw, RotateCcw, Save, Sparkles, Trash2, Upload, UserPlus, Users, Volume2, X } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { VoiceRecorderCard } from "@/components/admin/VoiceRecorderCard";
import { LivingPortrait } from "@/components/call/LivingPortrait";
import {
  apiFetch,
  EngineConfig,
  EngineHealthResponse,
  FamilyMember,
  getApiBaseUrl,
  ParentProfile,
  ParentRole,
  resolveMediaUrl,
  SimliFaceStatus,
} from "@/lib/api";

interface RelativePreset {
  role: string;
  label: string;
  display_name_th: string;
  nickname_th: string;
  self_pronoun: string;
  child_pronoun: string;
  greeting_th: string;
}

const RELATIVE_PRESETS: RelativePreset[] = [
  {
    role: "paternal_grandpa",
    label: "คุณปู่",
    display_name_th: "คุณปู่",
    nickname_th: "ปู่",
    self_pronoun: "ปู่",
    child_pronoun: "หลาน",
    greeting_th: "ว่าไงหลานรัก ปู่คิดถึงนะ วันนี้เป็นยังไงบ้าง",
  },
  {
    role: "paternal_grandma",
    label: "คุณย่า",
    display_name_th: "คุณย่า",
    nickname_th: "ย่า",
    self_pronoun: "ย่า",
    child_pronoun: "หลาน",
    greeting_th: "ว่าไงจ๊ะหลานย่า กินข้าวอิ่มหรือยังลูก",
  },
  {
    role: "maternal_grandpa",
    label: "คุณตา",
    display_name_th: "คุณตา",
    nickname_th: "ตา",
    self_pronoun: "ตา",
    child_pronoun: "หลาน",
    greeting_th: "หลานตาโทรมาหาแล้ว คิดถึงตารึเปล่า",
  },
  {
    role: "maternal_grandma",
    label: "คุณยาย",
    display_name_th: "คุณยาย",
    nickname_th: "ยาย",
    self_pronoun: "ยาย",
    child_pronoun: "หลาน",
    greeting_th: "จ้าหลานรัก ยายรอคุยด้วยอยู่นะ",
  },
  {
    role: "uncle",
    label: "คุณลุง",
    display_name_th: "คุณลุง",
    nickname_th: "ลุง",
    self_pronoun: "ลุง",
    child_pronoun: "หลาน",
    greeting_th: "เป็นยังไงบ้างหลาน มีเรื่องอะไรมาเล่าให้ลุงฟังไหม",
  },
  {
    role: "aunt",
    label: "คุณป้า",
    display_name_th: "คุณป้า",
    nickname_th: "ป้า",
    self_pronoun: "ป้า",
    child_pronoun: "หลาน",
    greeting_th: "สวัสดีจ้ะหลาน วันนี้สบายดีไหมเอ่ย",
  },
  {
    role: "na",
    label: "คุณน้า",
    display_name_th: "คุณน้า",
    nickname_th: "น้า",
    self_pronoun: "น้า",
    child_pronoun: "หลาน",
    greeting_th: "ว่าไงหลาน วันนี้น้าว่างคุยด้วยเต็มที่เลย",
  },
  {
    role: "ah",
    label: "คุณอา",
    display_name_th: "คุณอา",
    nickname_th: "อา",
    self_pronoun: "อา",
    child_pronoun: "หลาน",
    greeting_th: "เป็นยังไงบ้างหลานอา เล่าให้อาฟังหน่อย",
  },
];

function ProfilesCalibrationContent({ token }: { token: string }) {
  const [role, setRole] = useState<ParentRole>("mother");
  const [profiles, setProfiles] = useState<ParentProfile[]>([]);
  const [profile, setProfile] = useState<ParentProfile | null>(null);
  const [members, setMembers] = useState<FamilyMember[]>([]);

  // New relative (ปู่ ย่า ตา ยาย ญาติ) modal/panel state
  const [showAddRelative, setShowAddRelative] = useState(false);
  const [relRole, setRelRole] = useState("paternal_grandpa");
  const [relDisplayName, setRelDisplayName] = useState("คุณปู่");
  const [relNickname, setRelNickname] = useState("ปู่");
  const [relSelfPronoun, setRelSelfPronoun] = useState("ปู่");
  const [relChildPronoun, setRelChildPronoun] = useState("หลาน");
  const [relGreeting, setRelGreeting] = useState("ว่าไงหลานรัก ปู่คิดถึงนะ วันนี้เป็นยังไงบ้าง");
  const [relPersonality, setRelPersonality] = useState("");

  // New child/grandchild caller member state
  const [newName, setNewName] = useState("");
  const [newRelation, setNewRelation] = useState<"child" | "grandchild">("grandchild");
  const [newOrder, setNewOrder] = useState("");
  const [newFatherPronoun, setNewFatherPronoun] = useState("");
  const [newMotherPronoun, setNewMotherPronoun] = useState("");

  const [catchphraseInput, setCatchphraseInput] = useState("");
  const [testPhrase, setTestPhrase] = useState(
    "สวัสดีจ้ะลูก วันนี้เป็นยังไงบ้าง พ่อกับแม่คิดถึงนะ"
  );
  const [voiceVersion, setVoiceVersion] = useState(0);
  const [engineHealth, setEngineHealth] = useState<EngineHealthResponse | null>(null);
  const [switchingTtsMode, setSwitchingTtsMode] = useState<"" | "cloud_clone" | "local_f5" | "google_preset">("");
  const [isTestingTts, setIsTestingTts] = useState(false);
  const [testSpeechLevel, setTestSpeechLevel] = useState(0);
  const testRafRef = useRef<number>(0);
  const [resettingMedia, setResettingMedia] = useState<"" | "voice" | "all">("");
  const [simliStatus, setSimliStatus] = useState<SimliFaceStatus | null>(null);
  const [simliError, setSimliError] = useState("");
  const [syncingSimli, setSyncingSimli] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    return () => {
      cancelAnimationFrame(testRafRef.current);
    };
  }, []);

  const loadProfile = useCallback(async (targetRole: ParentRole) => {
    const [allProfiles, memberRows, healthRes] = await Promise.all([
      apiFetch<ParentProfile[]>("/profiles"),
      apiFetch<FamilyMember[]>("/members"),
      apiFetch<EngineHealthResponse>("/engine/health").catch(() => null),
    ]);
    setProfiles(allProfiles);
    setMembers(memberRows);
    setEngineHealth(healthRes);
    const chosen =
      allProfiles.find((p) => p.role === targetRole) || allProfiles[0] || null;
    setProfile(chosen);
    if (chosen) {
      if (chosen.role !== targetRole) setRole(chosen.role);
      setCatchphraseInput((chosen.catchphrases || []).join(", "));
      setSimliError("");
      const simliRes = await apiFetch<SimliFaceStatus>(
        `/profiles/${chosen.role}/simli-status`,
        {},
        token
      ).catch(() => null);
      setSimliStatus(simliRes);
    }
  }, [token]);

  useEffect(() => {
    void loadProfile(role);
  }, [role, loadProfile]);

  const applyPreset = (preset: RelativePreset) => {
    setRelRole(preset.role);
    setRelDisplayName(preset.display_name_th);
    setRelNickname(preset.nickname_th);
    setRelSelfPronoun(preset.self_pronoun);
    setRelChildPronoun(preset.child_pronoun);
    setRelGreeting(preset.greeting_th);
  };

  const handleCreateRelative = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!relDisplayName.trim()) return;
    setStatusMsg("");
    const created = await apiFetch<ParentProfile>(
      "/profiles",
      {
        method: "POST",
        body: JSON.stringify({
          role: relRole.trim() || undefined,
          display_name_th: relDisplayName.trim(),
          nickname_th: relNickname.trim(),
          self_pronoun: relSelfPronoun.trim() || relNickname.trim() || relDisplayName.trim(),
          child_pronoun: relChildPronoun.trim() || "หลาน",
          greeting_th: relGreeting.trim(),
          personality_prompt: relPersonality.trim(),
        }),
      },
      token
    );
    setShowAddRelative(false);
    setRelPersonality("");
    setStatusMsg(
      `เพิ่มโปรไฟล์ "${created.display_name_th}" (${created.nickname_th || created.role}) เรียบร้อยแล้ว`
    );
    setRole(created.role);
    await loadProfile(created.role);
  };

  const handleDeleteRelative = async () => {
    if (!profile || profile.role === "father" || profile.role === "mother") return;
    const removedName = profile.display_name_th;
    await apiFetch(`/profiles/${profile.role}`, { method: "DELETE" }, token);
    setStatusMsg(`ลบโปรไฟล์ "${removedName}" เรียบร้อยแล้ว`);
    setRole("mother");
    await loadProfile("mother");
  };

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

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profile) return;
    setStatusMsg("");
    const updated = await apiFetch<ParentProfile>(
      `/profiles/${profile.role}`,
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
    setProfiles((prev) => prev.map((p) => (p.role === updated.role ? updated : p)));
    setStatusMsg("บันทึกข้อมูลบุคลิก ชื่อเรียก และเสียง/ใบหน้าเรียบร้อยแล้ว");
  };

  const handleUpload = async (
    endpoint: "upload-voice" | "upload-video" | "upload-portrait",
    file: File | undefined
  ) => {
    if (!file || !profile) return;
    setStatusMsg("");
    try {
      const form = new FormData();
      form.append("file", file);
      const upRes = await apiFetch<{
        simli_face_id?: string;
        simli_status?: string;
        simli_error?: string;
      }>(`/profiles/${profile.role}/${endpoint}`, { method: "POST", body: form }, token);
      if (endpoint === "upload-voice") {
        setVoiceVersion((v) => v + 1);
      }
      await loadProfile(profile.role);
      const labelMap: Record<typeof endpoint, string> = {
        "upload-voice": "อัปโหลดเสียงอ้างอิงสำเร็จ",
        "upload-video": "อัปโหลดคลิป Idle Loop สำเร็จ",
        "upload-portrait": "อัปโหลดรูปภาพหน้าปกสำเร็จ",
      };
      if (endpoint === "upload-portrait" && upRes?.simli_face_id) {
        setSimliError("");
        setStatusMsg(
          `อัปโหลดรูปหน้าปกและส่งสร้างใบหน้า Simli สำเร็จ (Face ID: ${upRes.simli_face_id})`
        );
      } else if (endpoint === "upload-portrait" && upRes?.simli_error) {
        setSimliError(upRes.simli_error);
        setStatusMsg(`อัปโหลดรูปสำเร็จ (แต่ส่งขึ้น Simli ยังไม่ได้: ${upRes.simli_error})`);
      } else {
        setStatusMsg(labelMap[endpoint]);
      }
    } catch (err) {
      setStatusMsg(
        err instanceof Error ? `อัปโหลดไม่สำเร็จ: ${err.message}` : "อัปโหลดไฟล์ไม่สำเร็จ"
      );
    }
  };

  const handleSyncSimli = async (forceRegenerate: boolean) => {
    if (!profile || syncingSimli) return;
    setSyncingSimli(true);
    setSimliError("");
    setStatusMsg("");
    try {
      const res = await apiFetch<SimliFaceStatus>(
        `/profiles/${profile.role}/simli-sync`,
        {
          method: "POST",
          body: JSON.stringify({ force_regenerate: forceRegenerate }),
        },
        token
      );
      setSimliStatus(res);
      await loadProfile(profile.role);
      setStatusMsg(res.detail);
    } catch (err) {
      let detail = err instanceof Error ? err.message : String(err);
      try {
        const parsed = JSON.parse(detail) as { detail?: string };
        if (parsed?.detail) detail = parsed.detail;
      } catch {
        // Keep raw text
      }
      setSimliError(detail);
      setStatusMsg(`ซิงค์ใบหน้า Simli ไม่สำเร็จ: ${detail}`);
    } finally {
      setSyncingSimli(false);
    }
  };

  const handleRefreshSimliStatus = async () => {
    if (!profile || syncingSimli) return;
    setSyncingSimli(true);
    setSimliError("");
    try {
      const res = await apiFetch<SimliFaceStatus>(
        `/profiles/${profile.role}/simli-status`,
        {},
        token
      );
      setSimliStatus(res);
      setStatusMsg(res.detail);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "เช็คสถานะ Simli ไม่สำเร็จ";
      setSimliError(msg);
      setStatusMsg(`เช็คสถานะ Simli ไม่สำเร็จ: ${msg}`);
    } finally {
      setSyncingSimli(false);
    }
  };

  const handleSelectSimliFaceId = async (faceId: string, label: string) => {
    if (!profile || syncingSimli) return;
    setSyncingSimli(true);
    setSimliError("");
    try {
      await apiFetch<ParentProfile>(
        `/profiles/${profile.role}`,
        {
          method: "PUT",
          body: JSON.stringify({ avatar_id_cloud: faceId }),
        },
        token
      );
      await loadProfile(profile.role);
      setStatusMsg(
        faceId
          ? `ผูก Simli Face ID "${label}" เรียบร้อยแล้ว`
          : "สลับกลับไปใช้รูปถ่ายจริงขยับปากอัตโนมัติ (Living Portrait) แล้ว"
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "อัปเดต Face ID ไม่สำเร็จ";
      setSimliError(msg);
      setStatusMsg(msg);
    } finally {
      setSyncingSimli(false);
    }
  };

  const handleSaveRecordedVoice = async (
    file: File,
    transcriptToSave: string | null
  ) => {
    if (!profile) return;
    const targetRole = profile.role;
    const form = new FormData();
    form.append("file", file);
    await apiFetch(`/profiles/${targetRole}/upload-voice`, { method: "POST", body: form }, token);

    if (transcriptToSave) {
      await apiFetch<ParentProfile>(
        `/profiles/${targetRole}`,
        {
          method: "PUT",
          body: JSON.stringify({ voice_ref_text_local: transcriptToSave }),
        },
        token
      );
    }

    setVoiceVersion((v) => v + 1);
    await loadProfile(targetRole);
    setStatusMsg(
      transcriptToSave
        ? "บันทึกเสียงอ้างอิงที่อัดในระบบและข้อความถอดเสียงเรียบร้อยแล้ว"
        : "บันทึกเสียงอ้างอิงที่อัดในระบบเรียบร้อยแล้ว"
    );
  };

  const handleResetProfileMedia = async (target: "voice" | "all") => {
    if (!profile || resettingMedia) return;
    setResettingMedia(target);
    setStatusMsg("");
    try {
      const updated = await apiFetch<ParentProfile>(
        `/profiles/${profile.role}/reset-media`,
        {
          method: "POST",
          body: JSON.stringify({ target }),
        },
        token
      );
      setVoiceVersion((v) => v + 1);
      setProfile(updated);
      setProfiles((prev) => prev.map((p) => (p.role === updated.role ? updated : p)));
      setStatusMsg(
        target === "voice"
          ? "ล้างเสียงอ้างอิงและข้อความถอดเสียงของโปรไฟล์นี้แล้ว"
          : "รีเซ็ตสื่อทั้งหมด (เสียง รูปภาพ วิดีโอ) ของโปรไฟล์นี้แล้ว"
      );
    } catch (err) {
      setStatusMsg(
        err instanceof Error ? `รีเซ็ตสื่อไม่สำเร็จ: ${err.message}` : "รีเซ็ตสื่อไม่สำเร็จ"
      );
    } finally {
      setResettingMedia("");
    }
  };

  const handleSwitchTtsMode = async (
    mode: "cloud_clone" | "local_f5" | "google_preset"
  ) => {
    setSwitchingTtsMode(mode);
    setStatusMsg("");
    try {
      if (mode === "cloud_clone") {
        await apiFetch<EngineConfig>(
          "/engine/config",
          {
            method: "PUT",
            body: JSON.stringify({
              tts_provider: "openrouter",
              openrouter_tts_model: "fish-audio/s2.1-pro",
            }),
          },
          token
        );
        setStatusMsg(
          "เลือกทางเลือกที่ 1: Cloud โคลนเสียง (OpenRouter • fish-audio/s2.1-pro) แล้ว — หากติด ZDR กรุณาเปิดอนุญาตที่ openrouter.ai/settings/privacy"
        );
      } else if (mode === "local_f5") {
        await apiFetch<EngineConfig>(
          "/engine/config",
          {
            method: "PUT",
            body: JSON.stringify({ tts_provider: "f5_tts" }),
          },
          token
        );
        const startRes = await apiFetch<{ status: string; online: boolean; detail: string }>(
          "/engine/f5-tts/start",
          { method: "POST" },
          token
        );
        setStatusMsg(
          startRes.online
            ? `เลือกทางเลือกที่ 2: Local GPU โคลนเสียงในเครื่อง (F5-TTS-Thai) พร้อมใช้งานแล้ว (${startRes.detail})`
            : startRes.detail
        );
      } else {
        await apiFetch<EngineConfig>(
          "/engine/config",
          {
            method: "PUT",
            body: JSON.stringify({
              tts_provider: "openrouter",
              openrouter_tts_model: "google/gemini-2.5-flash-tts",
            }),
          },
          token
        );
        setStatusMsg("เลือกเสียงมาตรฐาน Google (gemini-2.5-flash-tts) แล้ว (เสียงสำเร็จรูป ไม่ใช้เสียงอัด)");
      }
      const updatedHealth = await apiFetch<EngineHealthResponse>("/engine/health").catch(() => null);
      setEngineHealth(updatedHealth);
    } catch (err) {
      let detail = err instanceof Error ? err.message : String(err);
      try {
        const parsed = JSON.parse(detail) as { detail?: string };
        if (parsed?.detail) detail = parsed.detail;
      } catch {
        // Keep raw error string
      }
      setStatusMsg(`สลับโหมดเสียงไม่สำเร็จ: ${detail}`);
    } finally {
      setSwitchingTtsMode("");
    }
  };

  const handleTestTts = async () => {
    if (!profile || isTestingTts) return;
    setIsTestingTts(true);
    setStatusMsg("");
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/v1/profiles/${profile.role}/test-tts`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Admin-Token": token,
        },
        body: JSON.stringify({ text: testPhrase }),
      });
      if (!res.ok) {
        const errText = await res.text();
        let detail = errText;
        try {
          const parsed = JSON.parse(errText) as { detail?: string };
          if (parsed?.detail) detail = parsed.detail;
        } catch {
          // Use raw response text
        }
        setStatusMsg(
          detail || "ยังไม่สามารถทดสอบเสียงได้ กรุณาตรวจสอบการตั้งค่าโหมดเสียง (1 หรือ 2)"
        );
        return;
      }
      const buf = await res.arrayBuffer();
      const int16 = new Int16Array(buf);
      const float32 = new Float32Array(int16.length);
      for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;
      const ctx = new AudioContext({ sampleRate: 24000 });
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.55;
      analyser.connect(ctx.destination);

      const audioBuf = ctx.createBuffer(1, float32.length, 24000);
      audioBuf.copyToChannel(float32, 0);
      const src = ctx.createBufferSource();
      src.buffer = audioBuf;
      src.connect(analyser);

      let playing = true;
      const samples = new Uint8Array(new ArrayBuffer(analyser.fftSize));
      const pump = () => {
        if (!playing) {
          setTestSpeechLevel(0);
          return;
        }
        analyser.getByteTimeDomainData(samples);
        let sumSq = 0;
        for (let i = 0; i < samples.length; i++) {
          const v = (samples[i] - 128) / 128;
          sumSq += v * v;
        }
        const rms = Math.sqrt(sumSq / samples.length);
        setTestSpeechLevel(Math.min(1, rms * 4.2));
        testRafRef.current = requestAnimationFrame(pump);
      };
      src.onended = () => {
        playing = false;
        cancelAnimationFrame(testRafRef.current);
        setTestSpeechLevel(0);
        void ctx.close();
      };
      src.start();
      testRafRef.current = requestAnimationFrame(pump);
    } finally {
      setIsTestingTts(false);
    }
  };

  if (!profile) {
    return <p className="text-sm text-[var(--ink-umber)]">กำลังโหลดโปรไฟล์...</p>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">โปรไฟล์พ่อแม่ ญาติผู้ใหญ่ &amp; ลูกหลาน</h1>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            ปรับชื่อเรียก (เช่น ม๊า / ป๊า / อากง / อาม่า), สรรพนาม, บุคลิกภาพ และเพิ่ม ปู่ ย่า ตา ยาย หรือญาติ ได้ไม่จำกัด
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowAddRelative((v) => !v)}
          className="btn-gold inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-sm font-semibold"
        >
          {showAddRelative ? <X className="h-4 w-4" /> : <UserPlus className="h-4 w-4" />}
          <span>{showAddRelative ? "ปิดหน้าต่างเพิ่มญาติ" : "เพิ่ม ปู่ / ย่า / ตา / ยาย / ญาติ"}</span>
        </button>
      </div>

      {/* Dynamic Profile Tabs (แม่ · พ่อ · ปู่ · ย่า · ตา · ยาย · ญาติ...) */}
      <div className="flex flex-wrap gap-2 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-1.5">
        {profiles.map((p) => {
          const active = role === p.role;
          return (
            <button
              key={p.role}
              type="button"
              onClick={() => setRole(p.role)}
              className={`rounded-xl px-4 py-2 text-sm font-medium transition-all ${
                active
                  ? "bg-[var(--accent-amber)] text-white shadow-sm"
                  : "text-[var(--ink-umber)] hover:bg-[var(--bg-linen)] hover:text-[var(--ink-charcoal)]"
              }`}
            >
              {p.display_name_th}
              {p.nickname_th ? ` (${p.nickname_th})` : ""}
            </button>
          );
        })}
      </div>

      {/* Add Relative Drawer */}
      {showAddRelative && (
        <form
          onSubmit={handleCreateRelative}
          className="glass-warm space-y-4 rounded-3xl p-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-xl font-bold text-[var(--ink-charcoal)]">
                เพิ่มโปรไฟล์ ปู่ ย่า ตา ยาย หรือญาติผู้ใหญ่
              </h2>
              <p className="text-xs text-[var(--ink-umber)]">
                กดเลือกแม่แบบด่วนด้านล่าง หรือกรอกชื่อและสรรพนามเองได้ทันที
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {RELATIVE_PRESETS.map((preset) => (
              <button
                key={preset.role}
                type="button"
                onClick={() => applyPreset(preset)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                  relDisplayName === preset.display_name_th
                    ? "border-[var(--accent-amber)] bg-[#fdf6ea] text-[var(--accent-honey)]"
                    : "border-[var(--border-warm)] bg-white text-[var(--ink-umber)] hover:border-[var(--accent-amber)]"
                }`}
              >
                + {preset.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">ชื่อที่แสดง</label>
              <input
                value={relDisplayName}
                onChange={(e) => setRelDisplayName(e.target.value)}
                placeholder="เช่น คุณปู่ / อากง / ป้านิด"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">ชื่อเรียกสั้น / ชื่อเล่น</label>
              <input
                value={relNickname}
                onChange={(e) => setRelNickname(e.target.value)}
                placeholder="เช่น ปู่ / อากง / ป้านิด"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">คำเรียกแทนตัว</label>
              <input
                value={relSelfPronoun}
                onChange={(e) => setRelSelfPronoun(e.target.value)}
                placeholder="เช่น ปู่ / ย่า / ตา / ยาย"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">คำเรียกผู้โทร</label>
              <input
                value={relChildPronoun}
                onChange={(e) => setRelChildPronoun(e.target.value)}
                placeholder="เช่น หลาน / ลูก"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">ประโยคทักทายเมื่อรับสาย</label>
              <input
                value={relGreeting}
                onChange={(e) => setRelGreeting(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">
                บุคลิกภาพ / นิสัยใจคอ (ไม่บังคับ — เว้นว่างระบบสร้างให้อัตโนมัติ)
              </label>
              <input
                value={relPersonality}
                onChange={(e) => setRelPersonality(e.target.value)}
                placeholder="เช่น ใจดี ชอบเล่านิทานและถามเรื่องเรียนของหลาน"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowAddRelative(false)}
              className="rounded-xl border border-[var(--border-warm)] bg-white px-4 py-2 text-sm font-medium text-[var(--ink-umber)]"
            >
              ยกเลิก
            </button>
            <button
              type="submit"
              className="btn-gold inline-flex items-center gap-2 rounded-xl px-5 py-2 text-sm font-semibold"
            >
              <Plus className="h-4 w-4" />
              สร้างโปรไฟล์ญาติทันที
            </button>
          </div>
        </form>
      )}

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
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">ชื่อที่แสดง</label>
              <input
                value={profile.display_name_th}
                onChange={(e) => setProfile({ ...profile, display_name_th: e.target.value })}
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">
                ชื่อเรียกสั้น / ชื่อเล่น (เช่น ม๊า, ป๊า, อากง)
              </label>
              <input
                value={profile.nickname_th}
                onChange={(e) => setProfile({ ...profile, nickname_th: e.target.value })}
                placeholder="เช่น ม๊า / ป๊า / ปู่ / ยาย"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">คำเรียกแทนตัว</label>
              <input
                value={profile.self_pronoun}
                onChange={(e) => setProfile({ ...profile, self_pronoun: e.target.value })}
                placeholder="เช่น แม่ / พ่อ / ปู่ / ยาย"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[var(--ink-umber)]">คำเรียกลูก/หลาน</label>
              <input
                value={profile.child_pronoun}
                onChange={(e) => setProfile({ ...profile, child_pronoun: e.target.value })}
                placeholder="เช่น ลูก / หลาน"
                className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="text-xs font-medium text-[var(--ink-umber)]">ชื่อลูกหลาน (ค่าเริ่มต้น)</label>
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
                ElevenLabs / Cloud Voice ID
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
              ข้อความถอดเสียงอ้างอิงสำหรับ OpenRouter / F5-TTS
            </label>
            <input
              value={profile.voice_ref_text_local}
              onChange={(e) => setProfile({ ...profile, voice_ref_text_local: e.target.value })}
              placeholder="คำพูดที่ตรงกับไฟล์เสียง voice_ref.wav"
              className="mt-1 w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-sm"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-amber)] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-honey)]"
            >
              <Save className="h-4 w-4" />
              บันทึกโปรไฟล์
            </button>

            {profile.role !== "father" && profile.role !== "mother" && (
              <button
                type="button"
                onClick={() => void handleDeleteRelative()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] px-4 py-2 text-xs font-semibold text-[var(--accent-terracotta)] hover:bg-[#fae2dc]"
              >
                <Trash2 className="h-3.5 w-3.5" />
                ลบโปรไฟล์นี้
              </button>
            )}
          </div>
        </form>

        {/* Media Calibration Sidebar */}
        <div className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
          <h2 className="font-display text-xl font-bold">สื่อต้นฉบับ &amp; ทดสอบเสียง</h2>

          <VoiceRecorderCard
            key={profile.role}
            profile={profile}
            voiceVersion={voiceVersion}
            onSaveRecording={handleSaveRecordedVoice}
          />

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

            {(profile.voice_ref_audio_local ||
              profile.voice_ref_text_local ||
              profile.portrait_url ||
              profile.idle_video_url) && (
              <div className="flex flex-wrap gap-2 pt-1">
                {(profile.voice_ref_audio_local || profile.voice_ref_text_local) && (
                  <button
                    type="button"
                    disabled={Boolean(resettingMedia)}
                    onClick={() => void handleResetProfileMedia("voice")}
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] px-3 py-2 text-xs font-semibold text-[var(--accent-terracotta)] hover:bg-[#fae2dc] disabled:opacity-50"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    {resettingMedia === "voice" ? "กำลังล้าง..." : "ล้างเสียงอ้างอิง"}
                  </button>
                )}
                <button
                  type="button"
                  disabled={Boolean(resettingMedia)}
                  onClick={() => void handleResetProfileMedia("all")}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] px-3 py-2 text-xs font-semibold text-[var(--accent-terracotta)] hover:bg-[#fae2dc] disabled:opacity-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  {resettingMedia === "all" ? "กำลังรีเซ็ต..." : "รีเซ็ตสื่อโปรไฟล์นี้ทั้งหมด"}
                </button>
              </div>
            )}
          </div>

          {profile.idle_video_url ? (
            <video
              src={resolveMediaUrl(profile.idle_video_url)}
              autoPlay
              loop
              muted
              playsInline
              className="aspect-video w-full rounded-2xl border border-[var(--border-warm)] object-cover"
            />
          ) : (
            <div className="aspect-[16/10] w-full overflow-hidden rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-linen)] shadow-inner">
              <LivingPortrait
                role={profile.role}
                displayNameTh={profile.display_name_th}
                nicknameTh={profile.nickname_th}
                selfPronoun={profile.self_pronoun}
                portraitUrl={profile.portrait_url}
                callState={testSpeechLevel > 0.03 ? "SPEAKING" : "LISTENING"}
                speechLevel={testSpeechLevel}
                variant="card"
              />
            </div>
          )}

          {/* Simli Cloud Avatar Sync Panel */}
          <div className="space-y-2.5 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-3.5">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--ink-espresso)]">
                <Sparkles className="h-3.5 w-3.5 text-[var(--accent-amber)]" />
                Simli Cloud Avatar (WebRTC)
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                  simliStatus?.ready
                    ? "bg-[#e7f4ec] text-[var(--accent-sage)]"
                    : simliStatus?.status === "pending" ||
                        simliStatus?.status === "processing" ||
                        simliStatus?.status === "queued"
                      ? "bg-[#fdf5e8] text-[var(--accent-amber)]"
                      : simliError
                        ? "bg-[#fdf1ed] text-[var(--accent-terracotta)]"
                        : simliStatus?.has_portrait && !profile.avatar_id_cloud
                          ? "bg-[#e7f4ec] text-[var(--accent-sage)]"
                          : "bg-[#fdf1ed] text-[var(--accent-terracotta)]"
                }`}
              >
                {simliStatus?.ready
                  ? "เชื่อมต่อ Simli 3D พร้อมใช้"
                  : simliStatus?.status === "pending" ||
                      simliStatus?.status === "processing" ||
                      simliStatus?.status === "queued"
                    ? `กำลังสร้าง 3D (${simliStatus.status})`
                    : simliError
                      ? "ติดโควตา / ซิงค์ไม่สำเร็จ"
                      : simliStatus?.api_key_configured === false
                        ? "ยังไม่ตั้งคีย์"
                        : simliStatus?.has_portrait && !profile.avatar_id_cloud
                          ? "ใช้รูปจริงขยับปากอัตโนมัติ"
                          : "ยังไม่ซิงค์"}
              </span>
            </div>

            {simliError && (
              <div className="space-y-1.5 rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] p-2.5 text-[11px] leading-relaxed text-[var(--accent-terracotta)]">
                <p className="font-medium">{simliError}</p>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                  <span className="text-[10px] text-[var(--ink-umber)]">
                    หมายเหตุ: รูปที่อัปโหลดแล้วขยับปากได้ทันทีด้วย Living Portrait
                  </span>
                  <a
                    href="https://app.simli.com/billing/generations"
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold underline hover:no-underline"
                  >
                    เติมโควตา Simli Trinity-2 ↗
                  </a>
                </div>
              </div>
            )}

            {!simliError && simliStatus?.detail && (
              <p className="text-[11px] leading-relaxed text-[var(--ink-umber)]">
                {simliStatus.detail}
              </p>
            )}

            {profile.avatar_id_cloud && (
              <div className="flex items-center justify-between gap-2">
                <p className="truncate font-mono text-[10px] text-[var(--ink-umber)]">
                  Face ID: {profile.avatar_id_cloud}
                </p>
                <button
                  type="button"
                  disabled={syncingSimli}
                  onClick={() => void handleSelectSimliFaceId("", "Living Portrait")}
                  className="shrink-0 text-[10px] font-semibold text-[var(--accent-terracotta)] underline hover:no-underline"
                >
                  ใช้รูปถ่ายจริงของโปรไฟล์นี้แทน
                </button>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={
                  syncingSimli ||
                  !simliStatus?.has_portrait ||
                  simliStatus?.api_key_configured === false
                }
                onClick={() => void handleSyncSimli(Boolean(profile.avatar_id_cloud))}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[var(--accent-amber)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-honey)] disabled:opacity-50"
              >
                {syncingSimli && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {profile.avatar_id_cloud
                  ? "ส่งรูปสร้าง Simli ใหม่"
                  : "ส่งรูปขึ้นสร้างใบหน้า Simli"}
              </button>
              <button
                type="button"
                disabled={syncingSimli || !simliStatus?.api_key_configured}
                onClick={() => void handleRefreshSimliStatus()}
                title="เช็คสถานะ Simli ล่าสุด"
                className="inline-flex items-center justify-center gap-1 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-2.5 py-1.5 text-xs font-medium hover:border-[var(--accent-amber)] disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncingSimli ? "animate-spin" : ""}`} />
                เช็ค
              </button>
            </div>

            {simliStatus?.api_key_configured && (
              <div className="space-y-1.5 border-t border-[var(--border-warm)]/70 pt-2">
                <p className="text-[10px] font-medium text-[var(--ink-umber)]">
                  หรือเลือกใบหน้า 3D สำเร็จรูปของ Simli เพื่อทดลองโทร WebRTC ฟรี 50 นาที/เดือน:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {(
                    profile.role === "father" ||
                    profile.role.includes("grandpa") ||
                    profile.role === "uncle"
                      ? [
                          { id: "9fcd5739-bf66-49a5-b525-d02d7f0bc2fc", label: "Hank (ชาย)" },
                          { id: "3bad681f-1b4a-4507-bc54-fbc675c191b7", label: "Victor (ชาย)" },
                          { id: "545fe1a4-2e42-4b11-81fc-fe0ac8aec4b7", label: "Kenji (เอเชีย)" },
                        ]
                      : [
                          { id: "084479bf-de7c-4df0-8d9c-5484193ecd27", label: "Mei (เอเชีย)" },
                          { id: "14c60d62-6ebf-424d-b626-1f4f91c33b04", label: "Anna (หญิง)" },
                          { id: "1d032d8b-0cff-4156-9f0d-f001f0738d9c", label: "Margaret (ผู้ใหญ่)" },
                        ]
                  ).map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      disabled={syncingSimli}
                      onClick={() => void handleSelectSimliFaceId(preset.id, preset.label)}
                      className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition ${
                        profile.avatar_id_cloud === preset.id
                          ? "border-[var(--accent-sage)] bg-[#e7f4ec] text-[var(--accent-sage)]"
                          : "border-[var(--border-warm)] bg-white text-[var(--ink-umber)] hover:border-[var(--accent-amber)]"
                      }`}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="space-y-2 border-t border-[var(--border-warm)] pt-4">
            <div className="flex items-center justify-between gap-2">
              <label className="text-xs font-semibold text-[var(--ink-espresso)]">
                เลือกโหมดเสียงพูด (1 หรือ 2)
              </label>
              {engineHealth?.providers.find((p) => p.module === "tts") && (
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    engineHealth.providers.find((p) => p.module === "tts")?.status === "online"
                      ? "bg-[#e7f4ec] text-[var(--accent-sage)]"
                      : "bg-[#fdf1ed] text-[var(--accent-terracotta)]"
                  }`}
                >
                  {engineHealth.providers.find((p) => p.module === "tts")?.status === "online"
                    ? "พร้อมใช้"
                    : "ออฟไลน์"}
                </span>
              )}
            </div>

            <div className="space-y-1.5">
              {(() => {
                const ttsProvider = engineHealth?.config.tts_provider;
                const orTtsModel = engineHealth?.config.openrouter_tts_model || "";
                const isCloudClone =
                  ttsProvider === "openrouter" && orTtsModel === "fish-audio/s2.1-pro";
                const isLocalF5 = ttsProvider === "f5_tts";
                const isGooglePreset =
                  ttsProvider === "openrouter" && orTtsModel.startsWith("google/");

                return (
                  <>
                    <button
                      type="button"
                      disabled={Boolean(switchingTtsMode)}
                      onClick={() => void handleSwitchTtsMode("cloud_clone")}
                      className={`w-full rounded-xl border px-3 py-2 text-left transition ${
                        isCloudClone
                          ? "border-[var(--accent-amber)] bg-[#fdf6ea]"
                          : "border-[var(--border-warm)] bg-[var(--bg-cream)] hover:border-[var(--accent-amber)]"
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs font-semibold text-[var(--ink-espresso)]">
                        <span>1) Cloud โคลนเสียง (OpenRouter • fish-audio/s2.1-pro)</span>
                        {switchingTtsMode === "cloud_clone" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent-amber)]" />
                        ) : (
                          isCloudClone && <Check className="h-3.5 w-3.5 text-[var(--accent-amber)]" />
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-[var(--ink-umber)]">
                        ใช้เสียงอัดผ่าน Cloud (ต้องเปิดอนุญาต Non-ZDR ที่ openrouter.ai/settings/privacy)
                      </p>
                    </button>

                    <button
                      type="button"
                      disabled={Boolean(switchingTtsMode)}
                      onClick={() => void handleSwitchTtsMode("local_f5")}
                      className={`w-full rounded-xl border px-3 py-2 text-left transition ${
                        isLocalF5
                          ? "border-[var(--accent-sage)] bg-[#eff6f1]"
                          : "border-[var(--border-warm)] bg-[var(--bg-cream)] hover:border-[var(--accent-sage)]"
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs font-semibold text-[var(--ink-espresso)]">
                        <span>2) Local GPU โคลนเสียงในเครื่อง (F5-TTS-Thai)</span>
                        {switchingTtsMode === "local_f5" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent-sage)]" />
                        ) : (
                          isLocalF5 && <Check className="h-3.5 w-3.5 text-[var(--accent-sage)]" />
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-[var(--ink-umber)]">
                        ใช้เสียงอัดผ่านการ์ดจอ NVIDIA ในเครื่อง ฟรี 100% ไม่ติด ZDR
                      </p>
                    </button>

                    <button
                      type="button"
                      disabled={Boolean(switchingTtsMode)}
                      onClick={() => void handleSwitchTtsMode("google_preset")}
                      className={`w-full rounded-xl border px-3 py-2 text-left transition ${
                        isGooglePreset
                          ? "border-[var(--accent-amber)] bg-[#fdf6ea]"
                          : "border-[var(--border-warm)] bg-[var(--bg-cream)] hover:border-[var(--accent-amber)]"
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs font-semibold text-[var(--ink-espresso)]">
                        <span>เสียงมาตรฐาน Google (gemini-2.5-flash-tts)</span>
                        {switchingTtsMode === "google_preset" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent-amber)]" />
                        ) : (
                          isGooglePreset && <Check className="h-3.5 w-3.5 text-[var(--accent-amber)]" />
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-[var(--ink-umber)]">
                        เสียงสำเร็จรูปผ่าน ZDR เสมอ (ไม่ได้ใช้เสียงที่อัด)
                      </p>
                    </button>
                  </>
                );
              })()}
            </div>
          </div>

          <div className="space-y-2 border-t border-[var(--border-warm)] pt-4">
            <label className="text-xs font-medium text-[var(--ink-umber)]">ทดลองฟังเสียงพูดภาษาไทย</label>
            <textarea
              rows={2}
              value={testPhrase}
              onChange={(e) => setTestPhrase(e.target.value)}
              className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-xs"
            />
            <button
              type="button"
              onClick={() => void handleTestTts()}
              disabled={isTestingTts}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-[var(--accent-amber)] bg-[#fdf6ea] py-2 text-xs font-semibold text-[var(--accent-honey)] hover:bg-[#f9ebd4] disabled:opacity-60"
            >
              {isTestingTts ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Volume2 className="h-4 w-4" />
              )}
              {isTestingTts ? "กำลังสังเคราะห์เสียง..." : "ทดลองสังเคราะห์เสียง (Test TTS)"}
            </button>
          </div>
        </div>
      </div>

      {/* Family Members Management: ลูก & หลาน */}
      <section className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
        <div className="flex items-center gap-2">
          <Users className="h-5 w-5 text-[var(--accent-amber)]" />
          <h2 className="font-display text-2xl font-bold">สมาชิกในบ้าน (ลูกและหลาน — ผู้โทรเข้า)</h2>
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
            <h3 className="text-sm font-semibold">เพิ่มลูกหรือหลานคนใหม่</h3>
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
