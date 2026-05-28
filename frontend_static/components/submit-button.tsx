"use client";

import { useFormStatus } from "react-dom";
import { LoaderIcon, CheckCircleFillIcon } from "./icons";
import { Button } from "./ui/button";

export function SubmitButton({
  children,
  isSuccessful,
}: {
  children: React.ReactNode;
  isSuccessful: boolean;
}) {
  const { pending } = useFormStatus();

  return (
    <Button
      type="submit"
      aria-disabled={pending || isSuccessful}
      disabled={pending || isSuccessful}
      className="relative"
    >
      {pending ? (
        <div className="flex items-center gap-2">
          <div className="animate-spin">
            <LoaderIcon size={16} />
          </div>
          <span>Loading...</span>
        </div>
      ) : isSuccessful ? (
        <div className="flex items-center gap-2">
          <CheckCircleFillIcon size={16} />
          <span>Success!</span>
        </div>
      ) : (
        children
      )}
    </Button>
  );
}

