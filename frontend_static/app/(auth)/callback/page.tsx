"use client";

// Callback page - redirects to login (Okta removed)
import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function CallbackPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/login/");
  }, [router]);

  return (
    <div className="flex h-dvh w-screen items-center justify-center bg-background">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
    </div>
  );
}
