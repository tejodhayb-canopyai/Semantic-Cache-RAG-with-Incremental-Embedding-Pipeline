import { toast as sonnerToast } from "sonner";

interface ToastProps {
  type: "success" | "error" | "info";
  description: string;
}

export function toast({ type, description }: ToastProps) {
  if (type === "success") {
    sonnerToast.success(description);
  } else if (type === "error") {
    sonnerToast.error(description);
  } else {
    sonnerToast(description);
  }
}

