import LoginForm from "@/components/login-form";
import { hasValidSession } from "@/lib/auth";
import { mailConfig, maskEmail } from "@/lib/mailer";
import { totpEnabled } from "@/lib/totp";
import { redirect } from "next/navigation";
export const dynamic = "force-dynamic";
export default async function LoginPage() {
    if (await hasValidSession())
        redirect("/");
    return <LoginForm totp={totpEnabled()} inbox={maskEmail(mailConfig().to)}/>;
}
