"use client";

import Link from "next/link";
import { PlusIcon, SettingsIcon } from "@/components/icons";
import { SidebarHistory } from "@/components/sidebar-history";
import { SidebarUserNav } from "@/components/sidebar-user-nav";
import { Button } from "@/components/ui/button";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarMenu,
  useSidebar,
} from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "./ui/tooltip";
import { useAuth } from "./auth-provider-static";
import { generateUUID } from "@/lib/utils";

export function AppSidebar() {
  const { user, isAdmin } = useAuth();
  const { setOpenMobile } = useSidebar();

  const handleNewChat = () => {
    setOpenMobile(false);
    const newChatId = generateUUID();
    window.location.href = `/chat/${newChatId}/`;
  };

  return (
    <Sidebar className="group-data-[side=left]:border-r-0">
      <SidebarHeader>
        <SidebarMenu>
          <div className="flex flex-row items-center justify-between">
            <Link
              href="/"
              className="flex flex-row items-center gap-3"
              onClick={() => setOpenMobile(false)}
            >
              <span className="cursor-pointer rounded-md px-2 font-semibold text-lg hover:bg-muted">
                Semantic RAG Chat
              </span>
            </Link>
            <div className="flex items-center gap-1">
              {isAdmin && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Link href="/admin/cache/">
                      <Button
                        className="h-8 p-1 md:h-fit md:p-2"
                        type="button"
                        variant="ghost"
                      >
                        <SettingsIcon size={18} />
                      </Button>
                    </Link>
                  </TooltipTrigger>
                  <TooltipContent align="end" className="hidden md:block">
                    Cache Admin
                  </TooltipContent>
                </Tooltip>
              )}
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    className="h-8 p-1 md:h-fit md:p-2"
                    onClick={handleNewChat}
                    type="button"
                    variant="ghost"
                  >
                    <PlusIcon />
                  </Button>
                </TooltipTrigger>
                <TooltipContent align="end" className="hidden md:block">
                  New Chat
                </TooltipContent>
              </Tooltip>
            </div>
          </div>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarHistory />
      </SidebarContent>
      <SidebarFooter>{user && <SidebarUserNav />}</SidebarFooter>
    </Sidebar>
  );
}
