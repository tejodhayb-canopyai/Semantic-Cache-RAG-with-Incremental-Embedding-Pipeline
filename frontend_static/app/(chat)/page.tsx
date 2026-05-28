"use client";

import { useState } from "react";
import { Chat } from "@/components/chat";
import { generateUUID } from "@/lib/utils";

export default function ChatPage() {
  // Generate UUID only ONCE on mount using lazy initializer
  // This ensures the same ID is used for all messages in this chat session
  const [id] = useState(() => generateUUID());

  return (
    <Chat
      id={id}
      initialMessages={[]}
      isReadonly={false}
    />
  );
}

