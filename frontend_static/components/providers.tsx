"use client";

// =============================================================================
// STATIC EXPORT MODE - Using client-side Okta auth
// =============================================================================
// This file has been modified for S3 static deployment.
// It now uses AuthProviderStatic instead of NextAuth's SessionProvider.
//
// To revert to NextAuth (for server-side deployment), uncomment the 
// ORIGINAL NEXTAUTH VERSION section below and comment out the STATIC VERSION.
// =============================================================================

import { SWRConfig } from "swr";
import { ThemeProvider } from "@/components/theme-provider";
import { AuthProviderStatic } from "@/components/auth-provider-static";
import { Toaster } from "sonner";

// =============================================================================
// STATIC VERSION (for S3 deployment)
// =============================================================================
export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <SWRConfig value={{ revalidateOnFocus: false }}>
      <ThemeProvider
        attribute="class"
        defaultTheme="system"
        disableTransitionOnChange
        enableSystem
      >
        <Toaster position="top-center" />
        <AuthProviderStatic>{children}</AuthProviderStatic>
      </ThemeProvider>
    </SWRConfig>
  );
}

// =============================================================================
// ORIGINAL NEXTAUTH VERSION (for server-side deployment - keep for reference)
// =============================================================================
// To revert: uncomment this section and comment out the STATIC VERSION above
// 
// import { SessionProvider } from "next-auth/react";
// import { AuthProvider } from "@/components/auth-provider";
//
// export function Providers({ children }: { children: React.ReactNode }) {
//   return (
//     <SessionProvider>
//       <SWRConfig value={{ revalidateOnFocus: false }}>
//         <ThemeProvider
//           attribute="class"
//           defaultTheme="system"
//           disableTransitionOnChange
//           enableSystem
//         >
//           <Toaster position="top-center" />
//           <AuthProvider>{children}</AuthProvider>
//         </ThemeProvider>
//       </SWRConfig>
//     </SessionProvider>
//   );
// }
// =============================================================================

