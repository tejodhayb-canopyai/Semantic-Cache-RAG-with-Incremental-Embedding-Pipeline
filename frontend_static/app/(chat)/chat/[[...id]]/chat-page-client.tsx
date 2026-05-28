"use client";

import { useEffect, useState } from "react";
import { Chat } from "@/components/chat";
import { generateUUID } from "@/lib/utils";
import type { Message } from "@/lib/types";

export default function ChatPageClient() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [chatId, setChatId] = useState<string | null>(null);

  useEffect(() => {
    const path = window.location.pathname;
    const match = path.match(/\/chat\/([^/]+)/);

    if (match && match[1]) {
      setChatId(match[1]);
    } else {
      const newId = generateUUID();
      setChatId(newId);
      window.history.replaceState({}, "", `/chat/${newId}/`);
    }
  }, []);

  if (!chatId) {
    return (
      <div className="flex h-dvh items-center justify-center">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <Chat
      key={chatId}
      id={chatId}
      initialMessages={messages}
      isReadonly={false}
    />
  );
}
