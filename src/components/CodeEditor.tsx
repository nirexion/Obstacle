import React, { useRef, useEffect, useMemo } from 'react';
import { Diagnostic } from '../obstacle/types';

interface CodeEditorProps {
  value: string;
  onChange: (next: string) => void;
  diagnostics: Diagnostic[];
  activeLine: number;
  jumpToLineRequest: { line: number; seq: number } | null;
  onCursorChange: (line: number, column: number) => void;
  onRunShortcut: () => void;
  onSaveShortcut: () => void;
}

const DECL_KEYWORDS = new Set([
  'module',
  'import',
  'fn',
  'action',
  'let',
  'mut',
  'store',
  'change',
  'seal',
  'type',
  'struct',
  'data',
  'enum',
  'trait',
  'interface',
  'implement',
  'world',
  'agent',
  'npc',
  'entity',
  'network',
  'component',
  'scene',
  'own',
  'borrow',
  'release',
  'allow',
  'async',
  'await',
  'tensor',
  'grad',
]);

const CONTROL_KEYWORDS = new Set([
  'if',
  'elif',
  'else',
  'when',
  'otherwise',
  'for',
  'in',
  'while',
  'loop',
  'return',
  'break',
  'continue',
  'match',
  'attempt',
  'rescue',
  'ensure',
  'raise',
  'and',
  'or',
  'not',
  'as',
]);

const BOOL_LITERALS = new Set(['true', 'false', 'enabled', 'disabled', 'Ok', 'Err', 'Some', 'None']);

const TYPE_NAMES = new Set([
  'Int',
  'Int8',
  'Int16',
  'Int32',
  'Int64',
  'UInt8',
  'UInt16',
  'UInt32',
  'UInt64',
  'Float',
  'Float16',
  'Float32',
  'Float64',
  'Bool',
  'String',
  'Text',
  'Char',
  'Byte',
  'Unit',
  'Void',
  'List',
  'Array',
  'Map',
  'Set',
  'Tuple',
  'Option',
  'Optional',
  'Result',
  'Range',
  'Error',
  'Tensor',
  'Vector',
  'Vec3',
  'Entity',
  'Scene',
  'Classification',
  'Transformer',
  'AdamW',
  'Batch',
]);

interface HighlightSegment {
  text: string;
  className?: string;
}

function tokenizeLineForHighlight(line: string): HighlightSegment[] {
  const segments: HighlightSegment[] = [];
  let i = 0;
  const n = line.length;

  while (i < n) {
    const ch = line[i];

    // Comment
    if (ch === '#') {
      segments.push({ text: line.slice(i), className: 'obs-tok-comment' });
      break;
    }

    // String literal
    if (ch === '"' || ch === "'") {
      const quote = ch;
      let j = i + 1;
      while (j < n) {
        if (line[j] === '\\' && j + 1 < n) {
          j += 2;
        } else if (line[j] === quote) {
          j += 1;
          break;
        } else {
          j += 1;
        }
      }
      segments.push({ text: line.slice(i, j), className: 'obs-tok-string' });
      i = j;
      continue;
    }

    // Number literal
    if (/[0-9]/.test(ch)) {
      let j = i + 1;
      while (j < n && /[0-9._eE+-]/.test(line[j])) {
        if ((line[j] === '+' || line[j] === '-') && line[j - 1] !== 'e' && line[j - 1] !== 'E') {
          break;
        }
        if (line[j] === '.' && line[j + 1] === '.') {
          break;
        }
        j += 1;
      }
      segments.push({ text: line.slice(i, j), className: 'obs-tok-number' });
      i = j;
      continue;
    }

    // Identifier / Keyword / Type / Function call
    if (/[A-Za-z_]/.test(ch)) {
      let j = i + 1;
      while (j < n && /[A-Za-z0-9_]/.test(line[j])) {
        j += 1;
      }
      const word = line.slice(i, j);
      let nextNonSpace = j;
      while (nextNonSpace < n && line[nextNonSpace] === ' ') {
        nextNonSpace += 1;
      }
      const isCall = line[nextNonSpace] === '(';

      let className: string | undefined;
      if (DECL_KEYWORDS.has(word)) {
        className = 'obs-tok-decl';
      } else if (CONTROL_KEYWORDS.has(word)) {
        className = 'obs-tok-keyword';
      } else if (BOOL_LITERALS.has(word)) {
        className = 'obs-tok-bool';
      } else if (TYPE_NAMES.has(word) || (/^[A-Z][A-Za-z0-9_]*$/.test(word) && !isCall)) {
        className = 'obs-tok-type';
      } else if (isCall) {
        className = 'obs-tok-fn';
      }

      segments.push({ text: word, className });
      i = j;
      continue;
    }

    // Operators & punctuation
    if (/[+\-*/%=<>!@:&|?.,(){}[\]]/.test(ch)) {
      segments.push({ text: ch, className: 'obs-tok-op' });
      i += 1;
      continue;
    }

    // Whitespace / other
    let j = i + 1;
    while (j < n && /\s/.test(line[j])) {
      j += 1;
    }
    segments.push({ text: line.slice(i, j) });
    i = j;
  }

  return segments;
}

export const CodeEditor: React.FC<CodeEditorProps> = ({
  value,
  onChange,
  diagnostics,
  activeLine,
  jumpToLineRequest,
  onCursorChange,
  onRunShortcut,
  onSaveShortcut,
}) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const highlightRef = useRef<HTMLDivElement>(null);
  const gutterRef = useRef<HTMLDivElement>(null);

  const lines = useMemo(() => value.split('\n'), [value]);
  const highlightedLines = useMemo(
    () => lines.map((line) => tokenizeLineForHighlight(line)),
    [lines]
  );

  const errorLineMap = useMemo(() => {
    const map = new Map<number, Diagnostic>();
    for (const diag of diagnostics) {
      if (!map.has(diag.line)) {
        map.set(diag.line, diag);
      }
    }
    return map;
  }, [diagnostics]);

  const updateCursorFromSelection = (el: HTMLTextAreaElement) => {
    const pos = el.selectionStart ?? 0;
    const before = el.value.slice(0, pos);
    const lineBreaks = before.split('\n');
    const line = lineBreaks.length;
    const column = lineBreaks[lineBreaks.length - 1].length + 1;
    onCursorChange(line, column);
  };

  useEffect(() => {
    if (!jumpToLineRequest || !textareaRef.current) return;
    const el = textareaRef.current;
    const targetLine = Math.max(1, Math.min(jumpToLineRequest.line, lines.length));
    let charOffset = 0;
    for (let idx = 0; idx < targetLine - 1; idx++) {
      charOffset += lines[idx].length + 1;
    }
    el.focus();
    el.setSelectionRange(charOffset, charOffset);
    const lineHeightPx = 22;
    const targetScrollTop = Math.max(0, (targetLine - 4) * lineHeightPx);
    el.scrollTop = targetScrollTop;
    if (highlightRef.current) highlightRef.current.scrollTop = targetScrollTop;
    if (gutterRef.current) gutterRef.current.scrollTop = targetScrollTop;
    onCursorChange(targetLine, 1);
  }, [jumpToLineRequest]);

  const handleScroll = () => {
    const el = textareaRef.current;
    if (!el) return;
    if (highlightRef.current) {
      highlightRef.current.scrollTop = el.scrollTop;
      highlightRef.current.scrollLeft = el.scrollLeft;
    }
    if (gutterRef.current) {
      gutterRef.current.scrollTop = el.scrollTop;
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    const el = e.currentTarget;

    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      onRunShortcut();
      return;
    }

    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      onSaveShortcut();
      return;
    }

    // Tab inserts 4 spaces; Shift+Tab unindents current line by up to 4 spaces
    if (e.key === 'Tab') {
      e.preventDefault();
      const start = el.selectionStart;
      const end = el.selectionEnd;

      if (e.shiftKey) {
        const lineStart = value.lastIndexOf('\n', start - 1) + 1;
        const lineText = value.slice(lineStart, end);
        const removeCount = Math.min(4, lineText.match(/^ */)?.[0].length ?? 0);
        if (removeCount > 0) {
          const next = value.slice(0, lineStart) + value.slice(lineStart + removeCount);
          onChange(next);
          requestAnimationFrame(() => {
            const newStart = Math.max(lineStart, start - removeCount);
            const newEnd = Math.max(lineStart, end - removeCount);
            el.setSelectionRange(newStart, newEnd);
            updateCursorFromSelection(el);
          });
        }
      } else {
        const next = value.slice(0, start) + '    ' + value.slice(end);
        onChange(next);
        requestAnimationFrame(() => {
          el.setSelectionRange(start + 4, start + 4);
          updateCursorFromSelection(el);
        });
      }
      return;
    }

    // Smart auto-indent on Enter
    if (e.key === 'Enter') {
      e.preventDefault();
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const lineStart = value.lastIndexOf('\n', start - 1) + 1;
      const currentLineBeforeCursor = value.slice(lineStart, start);
      const baseIndent = currentLineBeforeCursor.match(/^ */)?.[0] ?? '';
      const trimmed = currentLineBeforeCursor.trimEnd();
      const extraIndent = trimmed.endsWith(':') || trimmed.endsWith('{') ? '    ' : '';
      const insert = '\n' + baseIndent + extraIndent;
      const next = value.slice(0, start) + insert + value.slice(end);
      onChange(next);
      requestAnimationFrame(() => {
        const pos = start + insert.length;
        el.setSelectionRange(pos, pos);
        updateCursorFromSelection(el);
      });
    }
  };

  return (
    <div className="relative flex-1 flex overflow-hidden bg-white dark:bg-[#1e1e1e] select-text">
      {/* Line Number Gutter */}
      <div
        ref={gutterRef}
        aria-hidden="true"
        className="w-14 shrink-0 overflow-hidden py-3 pr-3 pl-2 text-right select-none bg-[#f8f8f8] dark:bg-[#1e1e1e] border-r border-slate-200 dark:border-[#2b2b2b] font-mono text-[13px] leading-[22px] tabular-nums"
      >
        {lines.map((_, idx) => {
          const lineNum = idx + 1;
          const diag = errorLineMap.get(lineNum);
          const isActive = lineNum === activeLine;
          return (
            <div
              key={lineNum}
              title={diag ? `${diag.stage}Error: ${diag.message}` : undefined}
              className={`h-[22px] flex items-center justify-end gap-1.5 ${
                diag
                  ? 'text-red-600 dark:text-red-400 font-semibold'
                  : isActive
                  ? 'text-slate-900 dark:text-[#e5e5e5] font-medium'
                  : 'text-slate-400 dark:text-[#6e7681]'
              }`}
            >
              {diag && (
                <span className="text-[10px] font-sans font-bold text-red-600 dark:text-red-400">
                  !
                </span>
              )}
              <span>{lineNum}</span>
            </div>
          );
        })}
      </div>

      {/* Synchronized Highlight Layer + Transparent Editable Textarea */}
      <div className="relative flex-1 overflow-hidden">
        <div
          ref={highlightRef}
          aria-hidden="true"
          className="absolute inset-0 overflow-hidden pointer-events-none py-3 px-4 font-mono text-[13px] leading-[22px] whitespace-pre"
        >
          {highlightedLines.map((segs, idx) => {
            const lineNum = idx + 1;
            const hasError = errorLineMap.has(lineNum);
            const isActive = lineNum === activeLine;
            return (
              <div
                key={lineNum}
                className={`min-h-[22px] -mx-4 px-4 ${
                  hasError
                    ? 'bg-red-500/12 dark:bg-red-500/15'
                    : isActive
                    ? 'bg-slate-100/80 dark:bg-[#2a2d2e]/70'
                    : ''
                }`}
              >
                {segs.length === 0 ? (
                  '\u00A0'
                ) : (
                  segs.map((seg, sIdx) => (
                    <span key={sIdx} className={seg.className}>
                      {seg.text}
                    </span>
                  ))
                )}
              </div>
            );
          })}
        </div>

        <textarea
          ref={textareaRef}
          aria-label="OBSTACLE source code editor"
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
            updateCursorFromSelection(e.currentTarget);
          }}
          onScroll={handleScroll}
          onKeyDown={handleKeyDown}
          onClick={(e) => updateCursorFromSelection(e.currentTarget)}
          onKeyUp={(e) => updateCursorFromSelection(e.currentTarget)}
          spellCheck={false}
          autoCapitalize="off"
          autoCorrect="off"
          wrap="off"
          className="absolute inset-0 w-full h-full py-3 px-4 bg-transparent text-transparent caret-slate-900 dark:caret-white selection:bg-[#0078d4]/25 font-mono text-[13px] leading-[22px] focus:outline-none resize-none overflow-auto whitespace-pre"
        />
      </div>
    </div>
  );
};
