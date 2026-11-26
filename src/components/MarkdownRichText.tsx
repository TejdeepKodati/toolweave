import React from "react";

interface MarkdownRichTextProps {
  content: string;
  onSelectCitation?: (chunkId: string) => void;
}

const INLINE_TOKEN_RE = /(\[DOC-\d+-C\d+\]|\*\*[^*]+\*\*|`[^`]+`)/g;
const INLINE_INNER_RE = /(\[DOC-\d+-C\d+\]|`[^`]+`)/g;

function renderInlineTokens(
  text: string,
  onSelectCitation?: (chunkId: string) => void,
  allowBold = true
): React.ReactNode[] {
  const parts = text.split(allowBold ? INLINE_TOKEN_RE : INLINE_INNER_RE);
  return parts.map((part, idx) => {
    if (!part) return null;

    if (/^\[DOC-\d+-C\d+\]$/.test(part)) {
      const chunkId = part.slice(1, -1);
      return (
        <button
          key={`cit-${idx}-${chunkId}`}
          type="button"
          onClick={() => onSelectCitation?.(chunkId)}
          title={`Inspect citation ${chunkId}`}
          className="mx-0.5 inline-flex items-center rounded border border-[#D4A037]/45 bg-[#D4A037]/12 px-1.5 py-px font-mono text-[11px] font-medium text-[#D4A037] transition-colors hover:bg-[#D4A037]/25"
        >
          {chunkId}
        </button>
      );
    }

    if (allowBold && part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={`b-${idx}`} className="font-semibold text-[#E8EFEA]">
          {renderInlineTokens(part.slice(2, -2), onSelectCitation, false)}
        </strong>
      );
    }

    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={`c-${idx}`}
          className="rounded border border-[#263832] bg-[#192622] px-1.5 py-0.5 font-mono text-[12px] text-[#E8EFEA]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }

    return <React.Fragment key={`t-${idx}`}>{part}</React.Fragment>;
  });
}

export function MarkdownRichText({ content, onSelectCitation }: MarkdownRichTextProps) {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];
  let listBuffer: string[] = [];

  const flushList = (keyPrefix: number) => {
    if (listBuffer.length === 0) return;
    const items = listBuffer;
    listBuffer = [];
    blocks.push(
      <ul key={`ul-${keyPrefix}`} className="my-2 space-y-1.5 pl-4 text-sm leading-relaxed text-[#E8EFEA]/95">
        {items.map((item, i) => (
          <li key={i} className="relative pl-3 before:absolute before:left-0 before:top-[0.62em] before:h-1.5 before:w-1.5 before:rounded-full before:bg-[#D4A037]">
            {renderInlineTokens(item, onSelectCitation)}
          </li>
        ))}
      </ul>
    );
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();

    if (!trimmed) {
      flushList(idx);
      return;
    }

    if (trimmed.startsWith("### ")) {
      flushList(idx);
      blocks.push(
        <h3
          key={`h3-${idx}`}
          className="mt-1 mb-2 font-display text-lg font-semibold tracking-tight text-[#E8EFEA]"
        >
          {renderInlineTokens(trimmed.slice(4), onSelectCitation)}
        </h3>
      );
      return;
    }

    if (trimmed.startsWith("> ")) {
      flushList(idx);
      blocks.push(
        <blockquote
          key={`bq-${idx}`}
          className="my-2 rounded-r border-l-2 border-[#F59E0B] bg-[#192622] px-3 py-2 text-xs leading-relaxed text-[#E8EFEA]"
        >
          {renderInlineTokens(trimmed.slice(2), onSelectCitation)}
        </blockquote>
      );
      return;
    }

    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      listBuffer.push(trimmed.slice(2));
      return;
    }

    flushList(idx);
    blocks.push(
      <p key={`p-${idx}`} className="my-1.5 text-sm leading-relaxed text-[#E8EFEA]/90">
        {renderInlineTokens(trimmed, onSelectCitation)}
      </p>
    );
  });

  flushList(lines.length);
  return <div className="min-w-0 break-words">{blocks}</div>;
}
