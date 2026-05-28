"use client";

import { motion } from "framer-motion";
import { Button } from "./ui/button";

type SuggestedActionsProps = {
  onSend: (message: string) => void;
};

export function SuggestedActions({ onSend }: SuggestedActionsProps) {
  const suggestedActions = [
    "What is the vacation policy?",
    "How do I reset my password?",
    "What are the payroll dates?",
    "How do I get API keys?",
  ];

  return (
    <div
      className="grid w-full auto-rows-fr gap-2 sm:grid-cols-2"
      data-testid="suggested-actions"
    >
      {suggestedActions.map((suggestedAction, index) => (
        <motion.div
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 20 }}
          initial={{ opacity: 0, y: 20 }}
          key={suggestedAction}
          transition={{ delay: 0.05 * index }}
          className="h-full"
        >
          <Button
            variant="outline"
            className="h-full w-full whitespace-normal p-3 text-left"
            onClick={() => onSend(suggestedAction)}
          >
            {suggestedAction}
          </Button>
        </motion.div>
      ))}
    </div>
  );
}
