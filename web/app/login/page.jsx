import LoginForm from "@/components/login-form";
import { getSession } from "@/lib/auth";
import { mailConfig, maskEmail } from "@/lib/mailer";
import { TRIAL, trialsEnabled } from "@/lib/trial";
import { totpEnabled } from "@/lib/totp";
import { redirect } from "next/navigation";
export const dynamic = "force-dynamic";
export default async function LoginPage({ searchParams }) {
    const session = await getSession();
    if (session?.role === "owner")
        redirect("/");
    const params = await searchParams;
    return <LoginForm totp={totpEnabled()} inbox={maskEmail(mailConfig().to)} ended={params?.trial === "ended"}
      trial={trialsEnabled() ? { minutes: TRIAL.minutes, aiQuestions: TRIAL.aiQuestions, active: session?.role === "trial" } : null}/>;
}
