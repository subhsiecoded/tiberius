import { redirect } from "next/navigation";
import { getSession } from "@/lib/auth";
import { TRIAL } from "@/lib/trial";
import Terminal from "@/components/terminal";
export const dynamic = "force-dynamic";
export default async function HomePage() {
    const session = await getSession();
    if (!session)
        redirect("/login");
    const trial = session.role === "trial" ? { endsAt: session.exp * 1000, aiQuestions: TRIAL.aiQuestions } : null;
    return <Terminal trial={trial}/>;
}
