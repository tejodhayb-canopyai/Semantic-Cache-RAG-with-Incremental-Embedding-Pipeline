"use client";

import { useState, useCallback } from "react";
import { useSWRConfig } from "swr";
import { ChatHeader } from "@/components/chat-header";
import { Messages } from "./messages";
import { MultimodalInput } from "./multimodal-input";
import { SuggestedActions } from "./suggested-actions";
import { chatApi, ApiError } from "@/lib/api";
import type { Message } from "@/lib/types";
import { generateUUID } from "@/lib/utils";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function Chat({
  id,
  initialMessages,
  isReadonly,
}: {
  id: string;
  initialMessages: Message[];
  isReadonly: boolean;
}) {
  const { mutate } = useSWRConfig();
  const [messages, setMessages] = useState<Message[]>(initialMessages);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const sendMessage = useCallback(
    async (messageText: string) => {
      if (!messageText.trim() || isLoading) return;

      const userMessage: Message = {
        id: generateUUID(),
        role: "user",
        content: messageText,
        createdAt: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, userMessage]);
      setInput("");
      setIsLoading(true);

      try {
        const response = await chatApi.sendMessage(messageText);

        const assistantMessage: Message = {
          id: generateUUID(),
          role: "assistant",
          content: response.answer,
          meta: response.meta,
          createdAt: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, assistantMessage]);
        mutate(`${API_BASE_URL}/api/history`);
      } catch (error) {
        console.error("Failed to send message:", error);
        const msg =
          error instanceof ApiError
            ? error.message
            : "Failed to get response. Please try again.";
        setMessages((prev) => [
          ...prev,
          {
            id: generateUUID(),
            role: "assistant",
            content: `Error: ${msg}`,
            createdAt: new Date().toISOString(),
          },
        ]);
      } finally {
        setIsLoading(false);
      }
    },
    [isLoading, mutate]
  );

  const handleSubmit = useCallback(() => {
    sendMessage(input);
  }, [input, sendMessage]);

  const handleStop = useCallback(() => {
    setIsLoading(false);
  }, []);

  return (
    <div className="overscroll-behavior-contain flex h-dvh min-w-0 touch-pan-y flex-col bg-background">
      <ChatHeader />

      <Messages
        chatId={id}
        isLoading={isLoading}
        messages={messages}
      />

      <div className="sticky bottom-0 z-10 mx-auto flex w-full max-w-4xl flex-col gap-4 border-t-0 bg-background px-2 pb-3 md:px-4 md:pb-4">
        {messages.length === 0 && !isLoading && (
          <SuggestedActions onSend={sendMessage} />
        )}

        {!isReadonly && (
          <MultimodalInput
            input={input}
            isLoading={isLoading}
            onStop={handleStop}
            onSubmit={handleSubmit}
            setInput={setInput}
          />
        )}
      </div>
    </div>
  );
}
