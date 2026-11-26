import { useEffect, useState } from "react";
import { BookOpenCheck, ChevronDown, ChevronRight, Search } from "lucide-react";
import { fetchRagCorpus } from "../api";
import type { RagCorpusResponse } from "../types";

export function RagCorpusView() {
  const [corpus, setCorpus] = useState<RagCorpusResponse | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedDocs, setExpandedDocs] = useState<Record<string, boolean>>({ "DOC-01": true });

  const loadCorpus = async (searchQuery?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchRagCorpus(searchQuery);
      setCorpus(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load RAG corpus");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadCorpus();
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    void loadCorpus(query);
  };

  return (
    <div className="flex-1 overflow-y-auto bg-[#0B1210] p-4 md:p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#263832] pb-4">
          <div>
            <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[#D4A037]">
              <BookOpenCheck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Hybrid Dense NumPy + SQLite FTS5 Corpus</span>
            </div>
            <h1 className="mt-1 font-display text-2xl font-semibold text-[#E8EFEA]">
              Engineering Reference Corpus &amp; RRF Search
            </h1>
            <p className="mt-1 text-xs text-[#93A89E]">
              {corpus
                ? `${corpus.total_documents} technical documents indexed across ${corpus.total_chunks} overlapping chunks.`
                : "Loading corpus statistics..."}
            </p>
          </div>
        </div>

        <form onSubmit={handleSearch} className="flex flex-wrap gap-2">
          <div className="relative min-w-[220px] flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#93A89E]"
              aria-hidden="true"
            />
            <input
              type="text"
              aria-label="Search RAG corpus"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Test hybrid RRF search (e.g. singleflight XFetch, SQLite WAL, Pydantic repair)..."
              className="w-full rounded border border-[#263832] bg-[#121C19] py-2 pl-9 pr-3 text-xs text-[#E8EFEA] placeholder:text-[#93A89E]/70"
            />
          </div>
          <button
            type="submit"
            className="rounded bg-[#D4A037] px-4 py-2 text-xs font-semibold text-[#0B1210] hover:bg-[#e1ae46]"
          >
            Hybrid Search
          </button>
          {corpus?.query && (
            <button
              type="button"
              onClick={() => {
                setQuery("");
                void loadCorpus("");
              }}
              className="rounded border border-[#263832] bg-[#121C19] px-3 py-2 text-xs text-[#93A89E] hover:text-[#E8EFEA]"
            >
              Clear
            </button>
          )}
        </form>

        {error && (
          <div className="rounded border border-[#F87171]/40 bg-[#F87171]/10 p-3 text-xs text-[#F87171]">
            {error}
          </div>
        )}

        {corpus && corpus.search_hits.length > 0 && (
          <div className="space-y-2.5">
            <div className="font-mono text-xs text-[#D4A037]">
              Top Hybrid RRF Hits for &ldquo;{corpus.query}&rdquo;
            </div>
            <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
              {corpus.search_hits.map((hit) => (
                <div
                  key={hit.chunk_id}
                  className="rounded-md border border-[#D4A037]/45 bg-[#121C19] p-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="rounded border border-[#D4A037]/45 bg-[#0B1210] px-1.5 py-0.5 font-mono text-[11px] text-[#D4A037]">
                      {hit.chunk_id}
                    </span>
                    <span className="font-mono text-[10px] text-[#93A89E]">
                      RRF {hit.score.toFixed(4)} | Dense {hit.dense_score.toFixed(3)} | BM25 {hit.bm25_score.toFixed(2)}
                    </span>
                  </div>
                  <div className="mt-1.5 font-display text-sm font-semibold text-[#E8EFEA]">
                    {hit.doc_title}
                  </div>
                  <div className="text-[11px] text-[#93A89E]">{hit.section}</div>
                  <p className="mt-2 rounded border border-[#263832] bg-[#0B1210] p-2 font-mono text-[11px] leading-relaxed text-[#E8EFEA]/90">
                    {hit.excerpt}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {loading ? (
          <div className="rounded border border-[#263832] bg-[#121C19] p-6 text-xs text-[#93A89E]">
            Loading indexed corpus documents...
          </div>
        ) : (
          <div className="space-y-2">
            {corpus?.documents.map((doc) => {
              const open = !!expandedDocs[doc.doc_id];
              return (
                <div
                  key={doc.doc_id}
                  className="rounded-md border border-[#263832] bg-[#121C19]"
                >
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedDocs((prev) => ({ ...prev, [doc.doc_id]: !prev[doc.doc_id] }))
                    }
                    className="flex w-full items-start justify-between gap-2 px-3.5 py-2.5 text-left hover:bg-[#192622]/50 sm:items-center"
                  >
                    <div className="flex min-w-0 flex-1 items-start gap-2 sm:items-center">
                      {open ? (
                        <ChevronDown className="mt-0.5 h-4 w-4 shrink-0 text-[#93A89E] sm:mt-0" aria-hidden="true" />
                      ) : (
                        <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-[#93A89E] sm:mt-0" aria-hidden="true" />
                      )}
                      <span className="shrink-0 font-mono text-xs text-[#D4A037]">{doc.doc_id}</span>
                      <span className="min-w-0 flex-1 break-words font-display text-sm font-semibold leading-snug text-[#E8EFEA]">
                        {doc.doc_title}
                      </span>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-[#93A89E]">
                      {doc.chunk_count} chunks
                    </span>
                  </button>

                  {open && (
                    <div className="space-y-2 border-t border-[#263832] bg-[#192622]/45 p-3">
                      {doc.chunks.map((ch) => (
                        <div
                          key={ch.chunk_id}
                          className="rounded border border-[#263832] bg-[#0B1210] p-2.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-[11px] text-[#D4A037]">
                              {ch.chunk_id} -- {ch.section}
                            </span>
                            <span className="font-mono text-[10px] text-[#93A89E]">
                              ~{ch.token_estimate} tokens
                            </span>
                          </div>
                          <p className="mt-1.5 text-xs leading-relaxed text-[#E8EFEA]/90">
                            {ch.content}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
