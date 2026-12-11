import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  FileCode2,
  Play,
  Wand2,
  CheckCircle2,
  FilePlus2,
  Sun,
  Moon,
  BookOpen,
  FlaskConical,
  Search,
  Map as MapIcon,
  Sparkles,
} from 'lucide-react';

export interface CommandItem {
  id: string;
  label: string;
  detail: string;
  category: 'File' | 'Command' | 'View';
  shortcut?: string;
  icon: 'file' | 'run' | 'fmt' | 'check' | 'new' | 'theme' | 'docs' | 'tests' | 'roadmap' | 'welcome';
  onSelect: () => void;
}

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  items: CommandItem[];
  isDark: boolean;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  items,
  isDark,
}) => {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isOpen) {
      setQuery('');
      setSelectedIndex(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [isOpen]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.detail.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
    );
  }, [items, query]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  if (!isOpen) return null;

  const renderIcon = (icon: CommandItem['icon']) => {
    const cls = 'w-4 h-4 shrink-0 text-slate-500 dark:text-[#9da5b4]';
    switch (icon) {
      case 'file':
        return <FileCode2 className="w-4 h-4 shrink-0 text-[#0078d4] dark:text-[#4fc1ff]" />;
      case 'run':
        return <Play className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />;
      case 'fmt':
        return <Wand2 className={cls} />;
      case 'check':
        return <CheckCircle2 className={cls} />;
      case 'new':
        return <FilePlus2 className={cls} />;
      case 'theme':
        return isDark ? <Sun className={cls} /> : <Moon className={cls} />;
      case 'docs':
        return <BookOpen className={cls} />;
      case 'tests':
        return <FlaskConical className={cls} />;
      case 'roadmap':
        return <MapIcon className={cls} />;
      case 'welcome':
        return <Sparkles className={cls} />;
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (filtered.length > 0 ? (prev + 1) % filtered.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) =>
        filtered.length > 0 ? (prev - 1 + filtered.length) % filtered.length : 0
      );
    } else if (e.key === 'Enter' && filtered[selectedIndex]) {
      e.preventDefault();
      filtered[selectedIndex].onSelect();
      onClose();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-black/45"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Quick Open and Command Palette"
        onKeyDown={handleKeyDown}
        className="w-full max-w-xl rounded-lg overflow-hidden bg-white dark:bg-[#252526] border border-slate-300 dark:border-[#3c3c3c] shadow-2xl"
      >
        <div className="flex items-center gap-2.5 px-3.5 py-2.5 border-b border-slate-200 dark:border-[#3c3c3c]">
          <Search className="w-4 h-4 text-slate-400 dark:text-[#858585] shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Type a file name or command (e.g., hello.obs, Run, Theme, Docs)..."
            className="flex-1 bg-transparent text-sm text-slate-900 dark:text-[#e5e5e5] placeholder:text-slate-400 dark:placeholder:text-[#858585] focus:outline-none"
          />
          <kbd className="text-[11px] font-mono text-slate-400 dark:text-[#858585]">ESC</kbd>
        </div>

        <div className="max-h-[340px] overflow-y-auto py-1">
          {filtered.length === 0 ? (
            <div className="px-4 py-8 text-center text-xs text-slate-500 dark:text-[#9da5b4]">
              No matching files or commands found.
            </div>
          ) : (
            filtered.map((item, idx) => {
              const active = idx === selectedIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setSelectedIndex(idx)}
                  onClick={() => {
                    item.onSelect();
                    onClose();
                  }}
                  className={`w-full flex items-center justify-between gap-3 px-3.5 py-2 text-left text-xs transition-colors ${
                    active
                      ? 'bg-[#0078d4] text-white'
                      : 'text-slate-800 dark:text-[#cccccc] hover:bg-slate-100 dark:hover:bg-[#2a2d2e]'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className={active ? 'brightness-200' : ''}>{renderIcon(item.icon)}</span>
                    <div className="min-w-0">
                      <div className="font-medium truncate">{item.label}</div>
                      <div
                        className={`text-[11px] truncate ${
                          active ? 'text-white/80' : 'text-slate-500 dark:text-[#8c95a6]'
                        }`}
                      >
                        {item.detail}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {item.shortcut && (
                      <span
                        className={`font-mono text-[11px] ${
                          active ? 'text-white/90' : 'text-slate-400 dark:text-[#858585]'
                        }`}
                      >
                        {item.shortcut}
                      </span>
                    )}
                    <span
                      className={`text-[11px] ${
                        active ? 'text-white/75' : 'text-slate-400 dark:text-[#6e7681]'
                      }`}
                    >
                      {item.category}
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
