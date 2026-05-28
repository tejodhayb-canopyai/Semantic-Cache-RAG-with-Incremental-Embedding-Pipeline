"use client";

import { cn } from "@/lib/utils";
import type { Message } from "@/lib/types";
import { SparklesIcon } from "./icons";
import { MessageActions } from "./message-actions";
import { Response } from "./elements/response";

export function PreviewMessage({
  chatId,
  message,
  isLoading,
}: {
  chatId: string;
  message: Message;
  isLoading: boolean;
}) {
  return (
    <div
      className="group/message fade-in w-full animate-in duration-200"
      data-role={message.role}
      data-testid={`message-${message.role}`}
    >
      <div
        className={cn("flex w-full items-start gap-2 md:gap-3", {
          "justify-end": message.role === "user",
          "justify-start": message.role === "assistant",
        })}
      >
        {message.role === "assistant" && (
          <div className="-mt-1 flex size-8 shrink-0 items-center justify-center rounded-full bg-background ring-1 ring-border">
            <SparklesIcon size={14} />
          </div>
        )}

        <div
          className={cn("flex flex-col gap-2", {
            "w-full": message.role === "assistant",
            "max-w-[calc(100%-2.5rem)] sm:max-w-[min(fit-content,80%)]":
              message.role === "user",
          })}
        >
          <div
            className={cn({
              "w-fit break-words rounded-2xl px-3 py-2 text-left text-white":
                message.role === "user",
              "bg-transparent px-0 py-0 text-left": message.role === "assistant",
            })}
            data-testid="message-content"
            style={
              message.role === "user"
                ? { backgroundColor: "#006cff" }
                : undefined
            }
          >
            {message.role === "user" ? (
              <div className="whitespace-pre-wrap">{message.content}</div>
            ) : (
              <Response>{message.content}</Response>
            )}
          </div>


          {message.role === "assistant" && message.meta && (
            <div className="mt-1 text-xs text-muted-foreground">
              [{message.meta.latency_seconds}s | {message.meta.cache_layer}
              {message.meta.agent_routed && ` | agent: ${message.meta.agent_routed}`}
              {message.meta.tools_used && message.meta.tools_used.length > 0 &&
                ` | tools: ${message.meta.tools_used.join(", ")}`}
              ]
            </div>
          )}
          {message.role === "assistant" && !isLoading && (
            <MessageActions chatId={chatId} message={message} />
          )}
        </div>
      </div>
    </div>
  );
}

export function ThinkingMessage() {
  return (
    <div
      className="group/message fade-in w-full animate-in duration-300"
      data-role="assistant"
      data-testid="message-assistant-loading"
    >
      <div className="flex items-start justify-start gap-3">
        <div className="-mt-1 flex size-8 shrink-0 items-center justify-center rounded-full bg-background ring-1 ring-border">
          <div className="animate-pulse">
            <SparklesIcon size={14} />
          </div>
        </div>

        <div className="flex w-full flex-col gap-2 md:gap-4">
          <div className="flex items-center gap-1 p-0 text-muted-foreground text-sm">
            <span className="animate-pulse">Thinking</span>
            <span className="inline-flex">
              <span className="animate-bounce [animation-delay:0ms]">.</span>
              <span className="animate-bounce [animation-delay:150ms]">.</span>
              <span className="animate-bounce [animation-delay:300ms]">.</span>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

