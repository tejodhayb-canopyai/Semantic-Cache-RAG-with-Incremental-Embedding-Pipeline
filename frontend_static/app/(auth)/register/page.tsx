"use client";

import { useRouter } from "next/navigation";
import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";

import { toast } from "@/components/toast";
import { useAuth } from "@/components/auth-provider-static";
import { AuthForm } from "@/components/auth-form";

export default function RegisterPage() {
  const router = useRouter();
  const { register, isAuthenticated, isLoading } = useAuth();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      router.replace("/");
    }
  }, [isLoading, isAuthenticated, router]);

  if (isLoading) {
    return (
      <div className="flex h-dvh w-screen items-center justify-center bg-background">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
      </div>
    );
  }

  if (isAuthenticated) {
    return null;
  }

  const handleSubmit = async (formData: FormData) => {
    const username = (formData.get("username") as string)?.trim();
    const email = (formData.get("email") as string)?.trim();
    const password = formData.get("password") as string;
    if (!username || !email || !password) {
      setError("All fields are required");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    setIsSubmitting(true);
    setError("");
    try {
      await register(username, email, password);
      router.replace("/");
    } catch (err: unknown) {
      const msg =
        err && typeof err === "object" && "message" in err
          ? (err as { message: string }).message
          : "Registration failed";
      setError(msg);
      toast({ type: "error", description: msg });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex h-dvh w-screen items-center justify-center bg-background">
      <div className="flex w-full max-w-md flex-col items-center gap-8 px-4">
        <motion.div
          animate={{ opacity: 1, scale: 1 }}
          initial={{ opacity: 0, scale: 0.9 }}
          transition={{ delay: 0.2 }}
        >
          <div className="relative size-24 overflow-hidden rounded-full border-2 border-black bg-black p-1 shadow-lg shadow-black/20">
            <Image
              alt="CanopyAI Logo"
              className="rounded-full object-cover"
              fill
              src="/images/canopyai_logo.png"
            />
          </div>
        </motion.div>

        <motion.div
          animate={{ opacity: 1, y: 0 }}
          className="text-center"
          initial={{ opacity: 0, y: 10 }}
          transition={{ delay: 0.3 }}
        >
          <h1 className="font-semibold text-2xl md:text-3xl whitespace-nowrap">
            Create Account
          </h1>
          <p className="mt-1 text-sm text-cyan-400">
            Semantic RAG Chat
          </p>
        </motion.div>

        <motion.div
          animate={{ opacity: 1, y: 0 }}
          className="w-full"
          initial={{ opacity: 0, y: 10 }}
          transition={{ delay: 0.4 }}
        >
          <AuthForm action={handleSubmit} mode="register">
            {error && (
              <div className="rounded-lg border border-red-500/50 bg-red-500/10 px-3 py-2 text-sm text-red-400">
                {error}
              </div>
            )}
            <button
              type="submit"
              disabled={isSubmitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-6 py-3 font-medium text-cyan-400 transition-all hover:bg-cyan-500/20 disabled:opacity-50"
            >
              {isSubmitting ? "Creating account..." : "Register"}
            </button>
          </AuthForm>
        </motion.div>

        <p className="text-sm text-zinc-500">
          Already have an account?{" "}
          <Link href="/login/" className="text-cyan-400 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
