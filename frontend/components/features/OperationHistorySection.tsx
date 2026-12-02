"use client";

import React, { useState, useEffect, useCallback } from "react";
import { RefreshCw, Trash2, ChevronDown, ChevronUp, ExternalLink, Clock, AlertTriangle } from "lucide-react";
import { API_BASE_URL, authorizedFetch } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";

export interface HistoryDetailField {
  label: string;
  value: string;
  href?: string;
}

export interface HistoryDisplayRow {
  id: string;
  title: string;
  subtitle?: string;
  badge: string;
  badgeTone?: "emerald" | "sky" | "amber" | "rose" | "neutral";
  timestamp: string;
  details: HistoryDetailField[];
}

export interface OperationHistorySectionProps {
  title: string;
  subtitle: string;
  endpoint: string;
  emptyText: string;
  refreshSignal?: number;
  pageSize?: number;
  mapItem: (raw: Record<string, unknown>) => HistoryDisplayRow;
}

const TONE_CLASSES: Record<NonNullable<HistoryDisplayRow["badgeTone"]>, string> = {
  emerald: "bg-emerald-500/10 border-emerald-500/30 text-emerald-300",
  sky: "bg-sky-500/10 border-sky-500/30 text-sky-300",
  amber: "bg-amber-500/10 border-amber-500/30 text-amber-300",
  rose: "bg-rose-500/10 border-rose-500/30 text-rose-300",
  neutral: "bg-white/[0.05] border-white/10 text-neutral-300",
};

function formatTimeLabel(iso: string): string {
  if (!iso) return "";
  const ts = new Date(iso);
  if (Number.isNaN(ts.getTime())) return iso;
  return ts.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function isSafeHttpUrl(url?: string): boolean {
  if (!url) return false;
  return /^https?:\/\//i.test(url.trim());
}

export default function OperationHistorySection({
  title,
  subtitle,
  endpoint,
  emptyText,
  refreshSignal = 0,
  pageSize = 8,
  mapItem,
}: OperationHistorySectionProps) {
  const { user } = useAuth();
  const [items, setItems] = useState<HistoryDisplayRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadPage = useCallback(
    async (offset = 0, append = false) => {
      if (!append) setLoading(true);
      setError("");
      try {
        const res = await authorizedFetch(`${API_BASE_URL}${endpoint}?limit=${pageSize}&offset=${offset}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        const rawList = (Array.isArray(data.items) ? data.items : []) as Record<string, unknown>[];
        const mapped = rawList.map(mapItem);
        setItems((prev) => (append ? [...prev, ...mapped] : mapped));
        setHasMore(Boolean(data.has_more));
      } catch {
        setError("Unable to load saved history right now.");
      } finally {
        setLoading(false);
      }
    },
    [endpoint, pageSize, mapItem]
  );

  // Clear stale user state on account switch/signout and load authenticated user's records
  useEffect(() => {
    setItems([]);
    setHasMore(false);
    setExpandedId(null);
    setConfirmDeleteId(null);
    setError("");
    if (user?.id) {
      void loadPage(0, false);
    } else {
      setLoading(false);
    }
  }, [user?.id, refreshSignal, loadPage]);

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    setError("");
    try {
      const res = await authorizedFetch(`${API_BASE_URL}${endpoint}/${encodeURIComponent(id)}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Delete failed.");
      setItems((prev) => prev.filter((item) => item.id !== id));
      if (expandedId === id) setExpandedId(null);
      setConfirmDeleteId(null);
    } catch {
      setError("Could not delete record.");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <section className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-white">{title}</h3>
          <p className="text-[11px] text-neutral-400 mt-0.5">{subtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => void loadPage(0, false)}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.04] hover:bg-white/[0.08] px-3 py-1.5 text-[11px] text-neutral-300 transition-colors"
        >
          <RefreshCw size={12} className={loading ? "animate-spin" : ""} />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300 flex items-center gap-2">
          <AlertTriangle size={14} className="shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && items.length === 0 ? (
        <div className="py-6 text-center text-xs text-neutral-500 border border-dashed border-white/10 rounded-xl">
          Loading saved history…
        </div>
      ) : items.length === 0 ? (
        <div className="py-6 px-4 text-center text-xs text-neutral-500 border border-dashed border-white/10 rounded-xl">
          {emptyText}
        </div>
      ) : (
        <div className="space-y-2.5">
          {items.map((row) => {
            const expanded = expandedId === row.id;
            const toneClass = TONE_CLASSES[row.badgeTone || "neutral"];
            return (
              <div
                key={row.id}
                className="rounded-xl border border-white/[0.07] bg-white/[0.02] overflow-hidden"
              >
                <div className="px-4 py-3 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => setExpandedId(expanded ? null : row.id)}
                    className="min-w-0 flex-1 text-left flex items-start sm:items-center gap-3"
                  >
                    <span className={`text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full border shrink-0 ${toneClass}`}>
                      {row.badge}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-medium text-white truncate">{row.title}</p>
                      <div className="flex flex-wrap items-center gap-2 mt-0.5 text-[11px] text-neutral-500">
                        {row.subtitle && <span className="truncate">{row.subtitle}</span>}
                        {row.timestamp && (
                          <span className="inline-flex items-center gap-1 shrink-0">
                            <Clock size={10} />
                            {formatTimeLabel(row.timestamp)}
                          </span>
                        )}
                      </div>
                    </div>
                  </button>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => setExpandedId(expanded ? null : row.id)}
                      className="rounded-lg border border-white/10 bg-white/[0.03] hover:bg-white/[0.08] px-2.5 py-1 text-[11px] text-neutral-300 inline-flex items-center gap-1"
                    >
                      <span>{expanded ? "Hide" : "Details"}</span>
                      {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                    </button>

                    {confirmDeleteId === row.id ? (
                      <>
                        <button
                          type="button"
                          onClick={() => void handleDelete(row.id)}
                          disabled={deletingId === row.id}
                          className="rounded-lg border border-rose-500/35 bg-rose-500/15 px-2.5 py-1 text-[11px] text-rose-300"
                        >
                          {deletingId === row.id ? "Deleting…" : "Confirm"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="text-[11px] text-neutral-500 hover:text-neutral-300 px-1"
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(row.id)}
                        title="Delete history entry"
                        className="rounded-lg border border-white/10 hover:border-rose-500/30 p-1.5 text-neutral-400 hover:text-rose-300 transition-colors"
                      >
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>
                </div>

                {expanded && row.details.length > 0 && (
                  <div className="px-4 py-3 border-t border-white/[0.06] bg-black/40 space-y-2">
                    {row.details.map((d, idx) => (
                      <div key={idx} className="text-xs">
                        <span className="text-[10px] font-mono uppercase tracking-wider text-neutral-500 block">
                          {d.label}
                        </span>
                        {d.href && isSafeHttpUrl(d.href) ? (
                          <a
                            href={d.href}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300 break-all"
                          >
                            <span>{d.value}</span>
                            <ExternalLink size={11} />
                          </a>
                        ) : (
                          <p className="text-neutral-300 whitespace-pre-wrap break-words font-mono text-[11px] mt-0.5">
                            {d.value}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}

          {hasMore && (
            <button
              type="button"
              onClick={() => void loadPage(items.length, true)}
              className="w-full py-2 rounded-xl border border-white/[0.08] bg-white/[0.02] hover:border-white/20 text-xs text-neutral-400 hover:text-white transition-colors"
            >
              Load more records
            </button>
          )}
        </div>
      )}
    </section>
  );
}
