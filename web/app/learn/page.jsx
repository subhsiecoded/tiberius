import { redirect } from "next/navigation";
import { hasValidSession } from "@/lib/auth";
import LearnApp from "@/components/learn/learn-app";
import course from "@/lib/learn/course.json";
import glossary from "@/lib/learn/glossary.json";

export const dynamic = "force-dynamic";
export const metadata = { title: "tiberius" };

export default async function LearnPage() {
    if (!(await hasValidSession()))
        redirect("/login");
    return <LearnApp course={course} glossary={glossary}/>;
}
