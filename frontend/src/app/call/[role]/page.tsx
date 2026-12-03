import { notFound } from "next/navigation";
import { VideoCallRoom } from "@/components/call/VideoCallRoom";
import { ParentRole } from "@/lib/api";

export function generateStaticParams() {
  return [{ role: "father" }, { role: "mother" }];
}

export default async function CallPage({
  params,
}: {
  params: Promise<{ role: string }>;
}) {
  const { role } = await params;
  if (role !== "father" && role !== "mother") {
    notFound();
  }
  return <VideoCallRoom role={role as ParentRole} />;
}
