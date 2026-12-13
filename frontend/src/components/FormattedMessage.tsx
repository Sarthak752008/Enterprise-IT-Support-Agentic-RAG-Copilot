"use client";

import type { ReactNode } from "react";

type MessageList =
  | { kind: "ordered"; start: number; indent: number; items: { text: string; bullets: string[] }[] }
  | { kind: "unordered"; items: string[] };

function renderInline(text: string, dark: boolean): ReactNode[] {
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]\n]+\]\(https:\/\/[^\s)]+\))/g);
  return tokens.map((token, idx) => {
    const link = token.match(/^\[([^\]\n]+)\]\((https:\/\/[^\s)]+)\)$/);
    if (link) {
      return (
        <a key={idx} href={link[2]} target="_blank" rel="noreferrer" className="underline underline-offset-2">
          {link[1]}
        </a>
      );
    }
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
  let list: MessageList | undefined;

  const textClass = dark ? "text-sm leading-relaxed text-zinc-100" : "text-sm leading-relaxed text-slate-800";
  const headingClass = dark ? "font-semibold text-white pt-1" : "font-semibold text-slate-900 pt-1";
  const listTextClass = dark ? "space-y-1.5 text-sm text-zinc-100" : "space-y-1 text-sm text-slate-800";

  function flushList(keyPrefix: string) {
    if (!list) return;
    if (list.kind === "ordered") {
      blocks.push(
        <ol key={keyPrefix} start={list.start} className={`list-decimal pl-5 ${listTextClass}`}>
          {list.items.map((item, i) => (
            <li key={i}>
              {renderInline(item.text, dark)}
              {item.bullets.length > 0 && (
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {item.bullets.map((bullet, j) => <li key={j}>{renderInline(bullet, dark)}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ol>
      );
    } else {
      blocks.push(
        <ul key={keyPrefix} className={`list-disc pl-5 ${listTextClass}`}>
          {list.items.map((item, i) => (
            <li key={i}>{renderInline(item, dark)}</li>
          ))}
        </ul>
      );
    }
    list = undefined;
  }

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) return;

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

    const indent = rawLine.search(/\S/);
    const orderedMatch = line.match(/^(\d{1,9})[.)]\s+(.+)$/);
    if (orderedMatch) {
      if (list?.kind !== "ordered") {
        flushList(`list-${idx}`);
        list = { kind: "ordered", start: Number(orderedMatch[1]), indent, items: [] };
      }
      list.items.push({ text: orderedMatch[2], bullets: [] });
      return;
    }

    const bulletMatch = line.match(/^[-*]\s+(.+)$/);
    if (bulletMatch) {
      if (list?.kind === "ordered" && indent > list.indent) {
        list.items[list.items.length - 1].bullets.push(bulletMatch[1]);
        return;
      }
      if (list?.kind !== "unordered") {
        flushList(`list-${idx}`);
        list = { kind: "unordered", items: [] };
      }
      list.items.push(bulletMatch[1]);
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
