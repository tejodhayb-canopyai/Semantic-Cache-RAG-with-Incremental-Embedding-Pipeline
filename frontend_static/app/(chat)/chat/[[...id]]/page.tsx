// =============================================================================
// CHAT PAGE - STATIC EXPORT VERSION (Optional Catch-All Route)
// =============================================================================
// This uses [[...id]] optional catch-all routing to handle:
// - /chat (no ID - creates new chat)
// - /chat/abc123 (existing chat ID)
// - /chat/any/nested/path (will use first segment as ID)
//
// For static export, we generate a single static page that handles all cases
// client-side. CloudFront 404 fallback ensures this page loads for any path.
// =============================================================================

import ChatPageClient from "./chat-page-client";

// For static export with optional catch-all, we need to return at least
// one params object. Empty array [[]] means generate the /chat route.
export function generateStaticParams() {
  return [
    { id: [] }, // This generates /chat (no ID)
  ];
}

export default function ChatPage() {
  return <ChatPageClient />;
}

