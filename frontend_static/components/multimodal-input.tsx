"use client";

import { useCallback, useRef, useState, useEffect } from "react";
import { toast } from "sonner";
import { useWindowSize } from "usehooks-ts";
import { cn } from "@/lib/utils";
import { ArrowUpIcon, StopIcon } from "./icons";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";

type MultimodalInputProps = {
  input: string;
  setInput: (value: string) => void;
  isLoading: boolean;
  onSubmit: () => void;
  onStop: () => void;
  className?: string;
};

export function MultimodalInput({
  input,
  setInput,
  isLoading,
  onSubmit,
  onStop,
  className,
}: MultimodalInputProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { width } = useWindowSize();

  const adjustHeight = useCallback(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "44px";
      textareaRef.current.style.height = `${Math.min(
        textareaRef.current.scrollHeight,
        200
      )}px`;
    }
  }, []);

  useEffect(() => {
    adjustHeight();
  }, [input, adjustHeight]);

  const handleInput = (event: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(event.target.value);
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!isLoading && input.trim()) {
        onSubmit();
      }
    }
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (isLoading) {
      toast.error("Please wait for the model to finish its response!");
    } else if (input.trim()) {
      onSubmit();
      if (width && width > 768) {
        textareaRef.current?.focus();
      }
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className={cn("relative flex w-full flex-col gap-4", className)}
    >
      <div className="rounded-xl border border-border bg-background p-3 shadow-xs transition-all duration-200 focus-within:border-border hover:border-muted-foreground/50">
        <div className="flex flex-row items-start gap-1 sm:gap-2">
          <Textarea
            autoFocus
            className="grow resize-none border-0 border-none bg-transparent p-2 text-sm outline-none ring-0 placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-0 focus-visible:ring-offset-0"
            data-testid="multimodal-input"
            onChange={handleInput}
            onKeyDown={handleKeyDown}
            placeholder="Send a message..."
            ref={textareaRef}
            rows={1}
            value={input}
            style={{ minHeight: "44px", maxHeight: "200px" }}
          />
        </div>
        <div className="flex items-center justify-end pt-2">
          {isLoading ? (
            <Button
              type="button"
              className="size-8 rounded-full bg-foreground p-1 text-background transition-colors duration-200 hover:bg-foreground/90"
              data-testid="stop-button"
              onClick={onStop}
            >
              <StopIcon size={14} />
            </Button>
          ) : (
            <Button
              type="submit"
              className="size-8 rounded-full bg-primary text-primary-foreground transition-colors duration-200 hover:bg-primary/90 disabled:bg-muted disabled:text-muted-foreground"
              data-testid="send-button"
              disabled={!input.trim()}
            >
              <ArrowUpIcon size={14} />
            </Button>
          )}
        </div>
      </div>
    </form>
  );
}

