"use client";

import type { ReactNode } from "react";

function renderInline(text: string, dark: boolean): ReactNode[] {
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((token, idx) => {
    if (token.startsWith("**") && token.endsWith("**") && token.length > 4) {
      return (
        <strong
          key={idx}
          className={dark ? "font-semibold text-white" : "font-semibold text-slate-900"}
        >
          {token.slice(2, -2)}
        </strong>
      );
    }
    if (token.startsWith("`") && token.endsWith("`") && token.length > 2) {
      return (
        <code
          key={idx}
          className={
            dark
              ? "rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[12px] text-zinc-100 border border-zinc-700"
              : "rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[12px] text-slate-900"
          }
        >
          {token.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{token}</span>;
  });
}

export function FormattedMessage({
  content,
  dark = false,
}: {
  content: string;
  dark?: boolean;
}) {
  const lines = content.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let listItems: { ordered: boolean; text: string }[] = [];

  const textClass = dark ? "text-sm leading-relaxed text-zinc-100" : "text-sm leading-relaxed text-slate-800";
  const headingClass = dark ? "font-semibold text-white pt-1" : "font-semibold text-slate-900 pt-1";
  const listTextClass = dark ? "space-y-1.5 text-sm text-zinc-100" : "space-y-1 text-sm text-slate-800";

  function flushList(keyPrefix: string) {
    if (listItems.length === 0) return;
    const isOrdered = listItems[0].ordered;
    const items = listItems;
    listItems = [];
    if (isOrdered) {
      blocks.push(
        <ol key={keyPrefix} className={`list-decimal pl-5 ${listTextClass}`}>
          {items.map((item, i) => (
            <li key={i}>{renderInline(item.text, dark)}</li>
          ))}
        </ol>
      );
    } else {
      blocks.push(
        <ul key={keyPrefix} className={`list-disc pl-5 ${listTextClass}`}>
          {items.map((item, i) => (
            <li key={i}>{renderInline(item.text, dark)}</li>
          ))}
        </ul>
      );
    }
  }

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(`list-${idx}`);
      return;
    }

    const headingMatch = line.match(/^#{1,3}\s+(.+)$/);
    if (headingMatch) {
      flushList(`list-${idx}`);
      blocks.push(
        <p key={`h-${idx}`} className={headingClass}>
          {renderInline(headingMatch[1], dark)}
        </p>
      );
      return;
    }

    const orderedMatch = line.match(/^\d+\.\s+(.+)$/);
    if (orderedMatch) {
      if (listItems.length > 0 && !listItems[0].ordered) {
        flushList(`list-${idx}`);
      }
      listItems.push({ ordered: true, text: orderedMatch[1] });
      return;
    }

    const bulletMatch = line.match(/^[-*]\s+(.+)$/);
    if (bulletMatch) {
      if (listItems.length > 0 && listItems[0].ordered) {
        flushList(`list-${idx}`);
      }
      listItems.push({ ordered: false, text: bulletMatch[1] });
      return;
    }

    flushList(`list-${idx}`);
    blocks.push(
      <p key={`p-${idx}`} className={textClass}>
        {renderInline(line, dark)}
      </p>
    );
  });

  flushList("list-end");

  return <div className="space-y-2">{blocks}</div>;
}
