"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider-static";
import { adminApi, type CacheEntry } from "@/lib/api";
import { Button } from "@/components/ui/button";

export default function AdminCachePage() {
  const router = useRouter();
  const { isAdmin, isLoading: authLoading } = useAuth();
  const [entries, setEntries] = useState<CacheEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [layer, setLayer] = useState("");
  const [search, setSearch] = useState("");
  const [invalidating, setInvalidating] = useState(false);
  const [clearing, setClearing] = useState(false);

  useEffect(() => {
    if (!authLoading && !isAdmin) {
      router.replace("/");
    }
  }, [authLoading, isAdmin, router]);

  useEffect(() => {
    if (!isAdmin) return;
    const load = async () => {
      setLoading(true);
      try {
        const data = await adminApi.listCacheEntries({
          layer: layer || undefined,
          limit: 200,
          search: search || undefined,
        });
        setEntries(Array.isArray(data) ? data : []);
      } catch {
        setEntries([]);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [isAdmin, layer, search]);

  const handleInvalidate = async (entryLayer: string, entryId: string) => {
    setInvalidating(true);
    try {
      await adminApi.invalidateEntry(entryLayer, entryId);
      setEntries((prev) =>
        prev.filter((e) => !(e.layer === entryLayer && e.id === entryId))
      );
    } finally {
      setInvalidating(false);
    }
  };

  const handleClear = async (params: {
    layer?: string;
    clear_all?: boolean;
  }) => {
    setClearing(true);
    try {
      await adminApi.clearCache(params);
      setEntries([]);
    } finally {
      setClearing(false);
    }
  };

  if (!authLoading && !isAdmin) {
    return null;
  }

  return (
    <div className="flex flex-col h-dvh">
      <header className="flex items-center gap-4 border-b px-4 py-3">
        <Link href="/">
          <Button variant="ghost" size="sm">
            ← Back to Chat
          </Button>
        </Link>
        <h1 className="text-xl font-semibold">Cache Admin</h1>
      </header>

      <div className="flex flex-wrap items-center gap-4 p-4 border-b">
        <select
          value={layer}
          onChange={(e) => setLayer(e.target.value)}
          className="rounded-md border bg-background px-3 py-2 text-sm"
        >
          <option value="">All layers</option>
          <option value="l1">L1 (Query)</option>
          <option value="l2">L2 (Tool)</option>
        </select>
        <input
          type="text"
          placeholder="Search..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="rounded-md border bg-background px-3 py-2 text-sm w-48"
        />
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => handleClear({ layer: "l1" })}
            disabled={clearing}
          >
            Clear L1
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => handleClear({ layer: "l2" })}
            disabled={clearing}
          >
            Clear L2
          </Button>
          <Button
            variant="destructive"
            size="sm"
            onClick={() => handleClear({ clear_all: true })}
            disabled={clearing}
          >
            Clear All
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-auto p-4">
        {loading ? (
          <div className="flex items-center justify-center py-12">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 px-2">Layer</th>
                  <th className="text-left py-2 px-2">ID</th>
                  <th className="text-left py-2 px-2">Query / Tool</th>
                  <th className="text-left py-2 px-2">Response / Result</th>
                  <th className="text-left py-2 px-2">Created</th>
                  <th className="text-left py-2 px-2">TTL</th>
                  <th className="text-left py-2 px-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((e) => (
                  <CacheRow
                    key={`${e.layer}-${e.id}`}
                    entry={e}
                    onInvalidate={() => handleInvalidate(e.layer, e.id)}
                    isInvalidating={invalidating}
                  />
                ))}
              </tbody>
            </table>
            {entries.length === 0 && (
              <div className="py-12 text-center text-muted-foreground">
                No cache entries found.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function CacheRow({
  entry,
  onInvalidate,
  isInvalidating,
}: {
  entry: CacheEntry;
  onInvalidate: () => void;
  isInvalidating: boolean;
}) {
  const text =
    entry.layer === "l1"
      ? (entry.query_text || "").slice(0, 60)
      : `${entry.tool_name || ""} ${(entry.parameters != null ? JSON.stringify(entry.parameters) : entry.query_text ?? "{}").slice(0, 40)}`;
  const response =
    entry.layer === "l1"
      ? (entry.response_text || "").slice(0, 80)
      : (entry.result ?? entry.response_text ?? "").slice(0, 80);
  const created = entry.created_at
    ? new Date(entry.created_at).toLocaleString()
    : "-";

  return (
    <tr className="border-b hover:bg-muted/50">
      <td className="py-2 px-2">{entry.layer.toUpperCase()}</td>
      <td className="py-2 px-2 font-mono text-xs">{entry.id.slice(0, 12)}...</td>
      <td className="py-2 px-2 max-w-[200px] truncate">{text}...</td>
      <td className="py-2 px-2 max-w-[200px] truncate">{response}...</td>
      <td className="py-2 px-2">{created}</td>
      <td className="py-2 px-2">{entry.ttl_seconds ?? "-"}s</td>
      <td className="py-2 px-2">
        <Button
          variant="outline"
          size="sm"
          onClick={onInvalidate}
          disabled={isInvalidating}
        >
          Invalidate
        </Button>
      </td>
    </tr>
  );
}
