"use client";

import { motion } from "framer-motion";
import Image from "next/image";

export function Greeting() {
  return (
    <div
      className="mx-auto mt-4 flex size-full max-w-3xl flex-col items-center justify-center px-4 text-center md:mt-16 md:px-8"
      key="overview"
    >
      <motion.div
        animate={{ opacity: 1, scale: 1 }}
        className="mb-4"
        exit={{ opacity: 0, scale: 0.9 }}
        initial={{ opacity: 0, scale: 0.9 }}
        transition={{ delay: 0.3 }}
      >
        <div className="relative size-20 overflow-hidden rounded-full border-2 border-black bg-black p-1 shadow-lg shadow-black/20">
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
        className="font-semibold text-xl md:text-2xl"
        exit={{ opacity: 0, y: 10 }}
        initial={{ opacity: 0, y: 10 }}
        transition={{ delay: 0.5 }}
      >
        Semantic RAG Chat
      </motion.div>

      <motion.div
        animate={{ opacity: 1, y: 0 }}
        className="mt-4 max-w-lg text-sm text-zinc-400 md:text-base"
        exit={{ opacity: 0, y: 10 }}
        initial={{ opacity: 0, y: 10 }}
        transition={{ delay: 0.6 }}
      >
        Your AI assistant for HR policies and technical support. Ask questions
        about vacation policies, payroll, password resets, and more.
      </motion.div>
    </div>
  );
}
