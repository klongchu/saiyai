import { VideoCallRoom } from "@/components/call/VideoCallRoom";
import { ParentRole } from "@/lib/api";

export function generateStaticParams() {
  return [
    { role: "father" },
    { role: "mother" },
    { role: "paternal_grandpa" },
    { role: "paternal_grandma" },
    { role: "maternal_grandpa" },
    { role: "maternal_grandma" },
  ];
}

export default async function CallPage({
  params,
}: {
  params: Promise<{ role: string }>;
}) {
  const { role } = await params;
  return <VideoCallRoom role={role as ParentRole} />;
}
