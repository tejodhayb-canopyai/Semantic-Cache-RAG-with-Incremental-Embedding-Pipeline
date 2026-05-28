"use client";

import { Input } from "./ui/input";
import { Label } from "./ui/label";

export function AuthForm({
  action,
  children,
  mode = "login",
  defaultEmail = "",
  defaultUsername = "",
}: {
  action: (formData: FormData) => void | Promise<void>;
  children: React.ReactNode;
  mode?: "login" | "register";
  defaultEmail?: string;
  defaultUsername?: string;
}) {
  return (
    <form action={action} className="flex flex-col gap-4 px-4 sm:px-16">
      <div className="flex flex-col gap-2">
        <Label
          className="font-normal text-zinc-600 dark:text-zinc-400"
          htmlFor="username"
        >
          Username
        </Label>
        <Input
          autoComplete="username"
          autoFocus
          className="bg-muted text-md md:text-sm"
          defaultValue={defaultUsername}
          id="username"
          name="username"
          placeholder="johndoe"
          required
          type="text"
        />
      </div>

      {mode === "register" && (
        <div className="flex flex-col gap-2">
          <Label
            className="font-normal text-zinc-600 dark:text-zinc-400"
            htmlFor="email"
          >
            Email Address
          </Label>
          <Input
            autoComplete="email"
            className="bg-muted text-md md:text-sm"
            defaultValue={defaultEmail}
            id="email"
            name="email"
            placeholder="user@acme.com"
            required
            type="email"
          />
        </div>
      )}

      <div className="flex flex-col gap-2">
        <Label
          className="font-normal text-zinc-600 dark:text-zinc-400"
          htmlFor="password"
        >
          Password
        </Label>
        <Input
          className="bg-muted text-md md:text-sm"
          id="password"
          name="password"
          required
          type="password"
        />
      </div>

      {children}
    </form>
  );
}
