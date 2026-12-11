/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import {
  Files,
  Search,
  FlaskConical,
  BookOpen,
  Play,
  Sun,
  Moon,
  PanelBottom,
  PanelLeft,
  ChevronRight,
  ChevronDown,
  FileCode2,
  FilePlus2,
  X,
  Wand2,
  CheckCircle2,
  Copy,
  Check,
  RotateCcw,
  Trash2,
  AlertCircle,
  Sparkles,
  Map as MapIcon,
} from 'lucide-react';
import {
  compileAndRunObstacle,
  runAutomatedCompilerTestSuite,
} from './obstacle/compiler';
import { EXAMPLE_PROGRAMS } from './obstacle/specs';
import { CompilationReport } from './obstacle/types';
import { CodeEditor } from './components/CodeEditor';
import { BottomPanel, BottomPanelTab } from './components/BottomPanel';
import { CommandPalette, CommandItem } from './components/CommandPalette';
import {
  WelcomeView,
  GuideView,
  TestsView,
  RoadmapView,
  QUICK_SNIPPETS,
} from './components/EditorViews';

type ActivitySection = 'explorer' | 'search' | 'tests' | 'learn';
type SpecialTabId = '__welcome__' | '__guide__' | '__tests__' | '__roadmap__';

interface WorkspaceFile {
  id: string;
  filename: string;
  folder: 'my-files' | 'getting-started' | 'ai-and-games' | 'error-examples';
  title: string;
  description: string;
  source: string;
  originalSource: string;
  isCustom?: boolean;
}

const CUSTOM_FILES_STORAGE_KEY = 'obstacle_ide_custom_files_v1';
const THEME_STORAGE_KEY = 'obstacle_ide_theme_v1';

const GETTING_STARTED_IDS = new Set([
  'hello',
  'v1-showcase',
  'variables-reassignment',
  'conditionals',
  'loops',
  'factorial',
]);

function buildInitialWorkspaceFiles(): WorkspaceFile[] {
  const builtIns: WorkspaceFile[] = EXAMPLE_PROGRAMS.map((ex) => {
    let folder: WorkspaceFile['folder'] = 'ai-and-games';
    if (ex.category === 'Diagnostics') {
      folder = 'error-examples';
    } else if (GETTING_STARTED_IDS.has(ex.id)) {
      folder = 'getting-started';
    }
    return {
      id: ex.id,
      filename: ex.filename,
      folder,
      title: ex.title,
      description: ex.description,
      source: ex.source,
      originalSource: ex.source,
    };
  });

  try {
    const saved = localStorage.getItem(CUSTOM_FILES_STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved) as WorkspaceFile[];
      if (Array.isArray(parsed)) {
        return [...parsed.map((f) => ({ ...f, folder: 'my-files' as const, isCustom: true })), ...builtIns];
      }
    }
  } catch {
    // Ignore storage read errors in restricted WebViews
  }

  return builtIns;
}

const FOLDER_META: Array<{
  id: WorkspaceFile['folder'];
  label: string;
}> = [
  { id: 'my-files', label: 'My Files' },
  { id: 'getting-started', label: 'Getting Started' },
  { id: 'ai-and-games', label: 'AI, Tensors & Worlds' },
  { id: 'error-examples', label: 'Error Diagnostics' },
];

const SPECIAL_TABS: Record<SpecialTabId, { label: string }> = {
  __welcome__: { label: 'Welcome' },
  __guide__: { label: 'Language Guide' },
  __tests__: { label: 'Test Runner' },
  __roadmap__: { label: 'Roadmap' },
};

function isSpecialTab(id: string): id is SpecialTabId {
  return id in SPECIAL_TABS;
}

export default function App() {
  const [isDark, setIsDark] = useState<boolean>(() => {
    try {
      const stored = localStorage.getItem(THEME_STORAGE_KEY);
      if (stored === 'light') return false;
      if (stored === 'dark') return true;
    } catch {
      // default dark
    }
    return true;
  });

  const [files, setFiles] = useState<WorkspaceFile[]>(() => buildInitialWorkspaceFiles());
  const [openTabs, setOpenTabs] = useState<string[]>([
    'hello',
    'v1-showcase',
    'agi-world-simulation',
  ]);
  const [activeTabId, setActiveTabId] = useState<string>('hello');

  const [activity, setActivity] = useState<ActivitySection>('explorer');
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 900 : true
  );
  const [expandedFolders, setExpandedFolders] = useState<Record<string, boolean>>({
    'my-files': true,
    'getting-started': true,
    'ai-and-games': true,
    'error-examples': false,
  });

  const [creatingFile, setCreatingFile] = useState(false);
  const [newFileName, setNewFileName] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [copiedNotice, setCopiedNotice] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  const [panelOpen, setPanelOpen] = useState(true);
  const [panelTab, setPanelTab] = useState<BottomPanelTab>('output');
  const [panelHeight, setPanelHeight] = useState(240);
  const [panelMaximized, setPanelMaximized] = useState(false);
  const [cliOutput, setCliOutput] = useState<string | null>(null);

  const [cursorPos, setCursorPos] = useState<{ line: number; column: number }>({
    line: 1,
    column: 1,
  });
  const [jumpRequest, setJumpRequest] = useState<{ line: number; seq: number } | null>(null);

  const activeFile = useMemo(() => {
    if (isSpecialTab(activeTabId)) return null;
    return files.find((f) => f.id === activeTabId) || null;
  }, [files, activeTabId]);

  const [report, setReport] = useState<CompilationReport>(() => {
    const initial = EXAMPLE_PROGRAMS.find((e) => e.id === 'hello') || EXAMPLE_PROGRAMS[0];
    return compileAndRunObstacle(initial.source, initial.filename, true);
  });

  const [testResults, setTestResults] = useState(() => runAutomatedCompilerTestSuite());

  // Sync Tailwind v4 class-based dark mode on <html>
  useEffect(() => {
    document.documentElement.classList.toggle('dark', isDark);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, isDark ? 'dark' : 'light');
    } catch {
      // ignore
    }
  }, [isDark]);

  // Persist user-created custom files
  useEffect(() => {
    try {
      const customOnly = files.filter((f) => f.isCustom);
      localStorage.setItem(CUSTOM_FILES_STORAGE_KEY, JSON.stringify(customOnly));
    } catch {
      // ignore
    }
  }, [files]);

  const invokeBackendCompile = useCallback(
    async (codeToRun: string, fileToRun: string, mode: 'run' | 'check' = 'run') => {
      try {
        const resp = await fetch('/api/obs/compile', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source: codeToRun, filename: fileToRun, mode }),
        });
        if (resp.ok) {
          const backendReport = (await resp.json()) as CompilationReport;
          if (backendReport && Array.isArray(backendReport.tokens)) {
            setReport(backendReport);
            return;
          }
        }
      } catch {
        // Offline / Android WebView fallback to isomorphic TypeScript OBIR VM
      }
      setReport(compileAndRunObstacle(codeToRun, fileToRun, mode === 'run'));
    },
    []
  );

  // Initial backend compilation sync
  useEffect(() => {
    const initial = EXAMPLE_PROGRAMS.find((e) => e.id === 'hello') || EXAMPLE_PROGRAMS[0];
    invokeBackendCompile(initial.source, initial.filename, 'run');
  }, [invokeBackendCompile]);

  // Global keyboard shortcuts (Ctrl/Cmd+K for Command Palette, Ctrl/Cmd+B for Sidebar)
  useEffect(() => {
    const onGlobalKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen((open) => !open);
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        setSidebarOpen((open) => !open);
      }
    };
    window.addEventListener('keydown', onGlobalKeyDown);
    return () => window.removeEventListener('keydown', onGlobalKeyDown);
  }, []);

  const openTab = useCallback(
    (tabId: string, shouldCompile = true) => {
      setOpenTabs((prev) => (prev.includes(tabId) ? prev : [...prev, tabId]));
      setActiveTabId(tabId);
      setCursorPos({ line: 1, column: 1 });

      if (!isSpecialTab(tabId) && shouldCompile) {
        const target = files.find((f) => f.id === tabId);
        if (target) {
          setReport(compileAndRunObstacle(target.source, target.filename, true));
          invokeBackendCompile(target.source, target.filename, 'run');
        }
      }
      if (typeof window !== 'undefined' && window.innerWidth < 900) {
        setSidebarOpen(false);
      }
    },
    [files, invokeBackendCompile]
  );

  const closeTab = (tabId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setOpenTabs((prev) => {
      const next = prev.filter((id) => id !== tabId);
      if (activeTabId === tabId) {
        const closedIdx = prev.indexOf(tabId);
        const fallback = next[Math.min(closedIdx, next.length - 1)] || '__welcome__';
        setActiveTabId(fallback);
        if (!isSpecialTab(fallback)) {
          const nextFile = files.find((f) => f.id === fallback);
          if (nextFile) {
            setReport(compileAndRunObstacle(nextFile.source, nextFile.filename, true));
          }
        }
      }
      return next;
    });
  };

  const handleUpdateSource = (nextSource: string) => {
    if (!activeFile) return;
    setFiles((prev) =>
      prev.map((f) => (f.id === activeFile.id ? { ...f, source: nextSource } : f))
    );
    setReport(compileAndRunObstacle(nextSource, activeFile.filename, true));
  };

  const handleRunActiveFile = useCallback(() => {
    const fileToRun = activeFile || files.find((f) => f.id === 'hello') || files[0];
    if (!fileToRun) return;
    if (!activeFile) {
      openTab(fileToRun.id, false);
    }
    const immediate = compileAndRunObstacle(fileToRun.source, fileToRun.filename, true);
    setReport(immediate);
    invokeBackendCompile(fileToRun.source, fileToRun.filename, 'run');
    setPanelOpen(true);
    setPanelTab(immediate.diagnostics.length > 0 ? 'problems' : 'output');
  }, [activeFile, files, invokeBackendCompile, openTab]);

  const handleRunCliCommand = useCallback(
    async (cmd: 'check' | 'build' | 'fmt' | 'debug') => {
      if (!activeFile) return;
      setPanelOpen(true);

      let handledByBackend = false;
      try {
        const resp = await fetch('/api/obs/cli', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            command: cmd,
            file: activeFile.filename,
            source: activeFile.source,
          }),
        });
        if (resp.ok) {
          const data = await resp.json();
          const combined = [data.stdout, data.stderr].filter(Boolean).join('\n');
          setCliOutput(`$ ${data.commandLine}\n${combined}`);
          handledByBackend = true;
          if (cmd === 'fmt' && typeof data.formattedSource === 'string') {
            setFiles((prev) =>
              prev.map((f) =>
                f.id === activeFile.id ? { ...f, source: data.formattedSource } : f
              )
            );
            invokeBackendCompile(data.formattedSource, activeFile.filename, 'run');
          }
        }
      } catch {
        // Offline fallback below
      }

      if (!handledByBackend) {
        if (cmd === 'fmt') {
          const formatted =
            activeFile.source
              .split('\n')
              .map((line) => line.replace(/\t/g, '    ').replace(/\s+$/, ''))
              .join('\n')
              .trimEnd() + '\n';
          setFiles((prev) =>
            prev.map((f) => (f.id === activeFile.id ? { ...f, source: formatted } : f))
          );
          setCliOutput(`$ obs fmt ${activeFile.filename}\nFormatted ${activeFile.filename} (4-space indentation).`);
        } else {
          const localReport = compileAndRunObstacle(
            activeFile.source,
            activeFile.filename,
            cmd !== 'check'
          );
          setReport(localReport);
          setCliOutput(
            `$ obs ${cmd} ${activeFile.filename}\n${
              localReport.diagnostics.length === 0
                ? `OK: ${localReport.tokens.length} tokens, ${localReport.obir?.instructions.length ?? 0} OBIR instructions.`
                : localReport.diagnostics.map((d) => d.formatted).join('\n')
            }`
          );
        }
      }

      if (cmd === 'check') {
        invokeBackendCompile(activeFile.source, activeFile.filename, 'check');
        setPanelTab('problems');
      } else if (cmd === 'build') {
        setPanelTab('obir');
      } else {
        setPanelTab('terminal');
      }
    },
    [activeFile, invokeBackendCompile]
  );

  const handleSaveShortcut = () => {
    if (!activeFile) return;
    setFiles((prev) =>
      prev.map((f) => (f.id === activeFile.id ? { ...f, originalSource: f.source } : f))
    );
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 1400);
  };

  const handleCreateCustomFile = (customTitle?: string, customSource?: string) => {
    const rawName = (customTitle ?? newFileName).trim() || `script_${Date.now().toString().slice(-3)}.obs`;
    const safeName = rawName.endsWith('.obs') ? rawName : `${rawName}.obs`;
    const id = `custom-${Date.now()}`;
    const starter =
      customSource ??
      `module ${safeName.replace(/\.obs$/, '').replace(/[^A-Za-z0-9_]/g, '_') || 'MyProgram'}

fn main() -> Void:
    let greeting: String = "Hello from ${safeName}!"
    print(greeting)

main()
`;
    const newFile: WorkspaceFile = {
      id,
      filename: safeName,
      folder: 'my-files',
      title: safeName,
      description: 'Custom OBSTACLE file saved locally in this browser.',
      source: starter,
      originalSource: starter,
      isCustom: true,
    };
    setFiles((prev) => [newFile, ...prev]);
    setExpandedFolders((prev) => ({ ...prev, 'my-files': true }));
    setOpenTabs((prev) => [...prev, id]);
    setActiveTabId(id);
    setCreatingFile(false);
    setNewFileName('');
    setReport(compileAndRunObstacle(starter, safeName, true));
    invokeBackendCompile(starter, safeName, 'run');
    setPanelOpen(true);
    setPanelTab('output');
  };

  const handleDeleteCustomFile = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setFiles((prev) => prev.filter((f) => f.id !== id));
    setOpenTabs((prev) => prev.filter((tabId) => tabId !== id));
    if (activeTabId === id) {
      setActiveTabId('hello');
    }
  };

  const handleCopyCode = async () => {
    if (!activeFile) return;
    try {
      await navigator.clipboard.writeText(activeFile.source);
      setCopiedNotice(true);
      setTimeout(() => setCopiedNotice(false), 1400);
    } catch {
      // ignore clipboard restrictions
    }
  };

  const handleResetActiveFile = () => {
    if (!activeFile) return;
    setFiles((prev) =>
      prev.map((f) => (f.id === activeFile.id ? { ...f, source: f.originalSource } : f))
    );
    setReport(compileAndRunObstacle(activeFile.originalSource, activeFile.filename, true));
    invokeBackendCompile(activeFile.originalSource, activeFile.filename, 'run');
  };

  const handleJumpToLine = (line: number) => {
    setJumpRequest((prev) => ({ line, seq: (prev?.seq ?? 0) + 1 }));
  };

  // Drag resize for bottom panel
  const resizingRef = useRef(false);
  const handleStartResize = (e: React.MouseEvent) => {
    e.preventDefault();
    resizingRef.current = true;
    const startY = e.clientY;
    const startHeight = panelHeight;

    const onMouseMove = (moveEvent: MouseEvent) => {
      if (!resizingRef.current) return;
      const delta = startY - moveEvent.clientY;
      const clamped = Math.max(130, Math.min(540, startHeight + delta));
      setPanelMaximized(false);
      setPanelHeight(clamped);
    };

    const onMouseUp = () => {
      resizingRef.current = false;
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
    };

    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
  };

  // Workspace text search results
  const searchMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    const results: Array<{ fileId: string; filename: string; line: number; text: string }> = [];
    for (const file of files) {
      const fileLines = file.source.split('\n');
      for (let i = 0; i < fileLines.length; i++) {
        if (fileLines[i].toLowerCase().includes(q)) {
          results.push({
            fileId: file.id,
            filename: file.filename,
            line: i + 1,
            text: fileLines[i].trim(),
          });
          if (results.length >= 60) return results;
        }
      }
    }
    return results;
  }, [files, searchQuery]);

  // Command Palette items
  const commandItems = useMemo<CommandItem[]>(() => {
    const fileItems: CommandItem[] = files.map((f) => ({
      id: `open-${f.id}`,
      label: f.filename,
      detail: f.title,
      category: 'File',
      icon: 'file',
      onSelect: () => openTab(f.id),
    }));

    const actions: CommandItem[] = [
      {
        id: 'cmd-run',
        label: 'Run Current Program',
        detail: 'Compile and execute the active .obs file',
        category: 'Command',
        shortcut: 'Ctrl+Enter',
        icon: 'run',
        onSelect: () => handleRunActiveFile(),
      },
      {
        id: 'cmd-new',
        label: 'New OBSTACLE File',
        detail: 'Create a new .obs file in My Files',
        category: 'Command',
        icon: 'new',
        onSelect: () => {
          setActivity('explorer');
          setSidebarOpen(true);
          setCreatingFile(true);
        },
      },
      {
        id: 'cmd-fmt',
        label: 'Format Current File (obs fmt)',
        detail: 'Clean indentation and spacing',
        category: 'Command',
        icon: 'fmt',
        onSelect: () => handleRunCliCommand('fmt'),
      },
      {
        id: 'cmd-check',
        label: 'Type Check Current File (obs check)',
        detail: 'Verify syntax and static types',
        category: 'Command',
        icon: 'check',
        onSelect: () => handleRunCliCommand('check'),
      },
      {
        id: 'cmd-theme',
        label: isDark ? 'Switch to Light Theme' : 'Switch to Dark Theme',
        detail: 'Toggle VS Code Light+ / Dark+ appearance',
        category: 'Command',
        icon: 'theme',
        onSelect: () => setIsDark((d) => !d),
      },
      {
        id: 'view-welcome',
        label: 'Open Welcome & Quick Start',
        detail: '30-second OBSTACLE cheatsheet and starter templates',
        category: 'View',
        icon: 'welcome',
        onSelect: () => openTab('__welcome__', false),
      },
      {
        id: 'view-guide',
        label: 'Open Language Guide & EBNF',
        detail: 'Types, syntax rules, interactive examples, and grammar',
        category: 'View',
        icon: 'docs',
        onSelect: () => openTab('__guide__', false),
      },
      {
        id: 'view-tests',
        label: 'Open Test Runner',
        detail: 'Run compiler unit tests and CLI end-to-end checks',
        category: 'View',
        icon: 'tests',
        onSelect: () => openTab('__tests__', false),
      },
      {
        id: 'view-roadmap',
        label: 'Open Project Roadmap',
        detail: 'View OBSTACLE compiler & runtime milestones',
        category: 'View',
        icon: 'roadmap',
        onSelect: () => openTab('__roadmap__', false),
      },
    ];

    return [...actions, ...fileItems];
  }, [files, isDark, openTab, handleRunActiveFile, handleRunCliCommand]);

  const testsPassed = testResults.filter((t) => t.passed).length;

  const handleActivityClick = (section: ActivitySection) => {
    if (activity === section && sidebarOpen) {
      setSidebarOpen(false);
    } else {
      setActivity(section);
      setSidebarOpen(true);
    }
  };

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-[#f3f3f3] dark:bg-[#1e1e1e] text-slate-900 dark:text-[#cccccc] select-none">
      {/* VS Code Top Title Bar */}
      <header className="h-11 shrink-0 flex items-center justify-between gap-4 px-3 bg-[#e8e8e8] dark:bg-[#181818] border-b border-slate-300 dark:border-[#2b2b2b] z-30">
        {/* Left: Sidebar Toggle + Wordmark + Active Breadcrumb */}
        <div className="flex items-center gap-2.5 min-w-0 shrink-0">
          <button
            type="button"
            onClick={() => setSidebarOpen((o) => !o)}
            title="Toggle Sidebar (Ctrl+B)"
            aria-label="Toggle sidebar"
            className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
          >
            <PanelLeft className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => openTab('__welcome__', false)}
            className="text-sm font-bold tracking-tight text-slate-900 dark:text-white font-display whitespace-nowrap shrink-0"
          >
            OBSTACLE
          </button>
          <span className="hidden sm:inline text-slate-400 dark:text-[#555555]" aria-hidden="true">
            /
          </span>
          <span className="hidden sm:inline text-xs font-mono text-slate-600 dark:text-[#969696] truncate max-w-[200px]">
            {activeFile
              ? activeFile.filename
              : isSpecialTab(activeTabId)
              ? SPECIAL_TABS[activeTabId].label
              : 'Welcome'}
          </span>
        </div>

        {/* Center: VS Code Command Palette Search Trigger */}
        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="flex-1 max-w-md h-7 px-3 rounded-md bg-white dark:bg-[#252526] border border-slate-300 dark:border-[#3c3c3c] hover:border-slate-400 dark:hover:border-[#555555] flex items-center justify-between gap-2 text-xs text-slate-500 dark:text-[#969696] transition-colors min-w-0"
        >
          <span className="flex items-center gap-2 truncate">
            <Search className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Search files or commands...</span>
          </span>
          <kbd className="hidden md:inline font-mono text-[11px] text-slate-400 dark:text-[#6e7681] shrink-0">
            Ctrl+K
          </kbd>
        </button>

        {/* Right: Single Primary Action */}
        <div className="flex items-center shrink-0">
          <button
            type="button"
            onClick={handleRunActiveFile}
            title="Run current file (Ctrl+Enter)"
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#0078d4] hover:bg-[#106ebe] text-white text-xs font-medium transition-colors whitespace-nowrap shrink-0"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            <span>Run</span>
          </button>
        </div>
      </header>

      {/* Main Workbench Area: Activity Bar + Sidebar + Editor/Panel Column */}
      <div className="flex-1 flex min-h-0 relative overflow-hidden">
        {/* Far-Left VS Code Activity Bar */}
        <aside
          aria-label="Workspace navigation"
          className="w-12 shrink-0 flex flex-col items-center justify-between py-2 bg-[#e8e8e8] dark:bg-[#181818] border-r border-slate-300 dark:border-[#2b2b2b] z-20"
        >
          <div className="flex flex-col items-center gap-1 w-full">
            {(
              [
                { id: 'explorer', label: 'Explorer (Files)', icon: Files },
                { id: 'search', label: 'Search in Files', icon: Search },
                { id: 'tests', label: 'Test Runner', icon: FlaskConical },
                { id: 'learn', label: 'Learn & Docs', icon: BookOpen },
              ] as const
            ).map((item) => {
              const Icon = item.icon;
              const isActive = sidebarOpen && activity === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  title={item.label}
                  aria-label={item.label}
                  onClick={() => handleActivityClick(item.id)}
                  className={`relative w-10 h-10 rounded flex items-center justify-center transition-colors ${
                    isActive
                      ? 'text-slate-900 dark:text-white bg-slate-300/60 dark:bg-[#2a2d2e]'
                      : 'text-slate-500 dark:text-[#858585] hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  <Icon className="w-5 h-5" />
                </button>
              );
            })}
          </div>

          <div className="flex flex-col items-center gap-1 w-full">
            <button
              type="button"
              onClick={() => setPanelOpen((o) => !o)}
              title={panelOpen ? 'Hide Bottom Panel' : 'Show Bottom Panel'}
              aria-label="Toggle bottom panel"
              className={`w-10 h-10 rounded flex items-center justify-center transition-colors ${
                panelOpen
                  ? 'text-slate-900 dark:text-white'
                  : 'text-slate-500 dark:text-[#858585] hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <PanelBottom className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={() => setIsDark((d) => !d)}
              title={isDark ? 'Switch to Light Theme' : 'Switch to Dark Theme'}
              aria-label="Toggle color theme"
              className="w-10 h-10 rounded flex items-center justify-center text-slate-500 dark:text-[#858585] hover:text-slate-900 dark:hover:text-white transition-colors"
            >
              {isDark ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
            </button>
          </div>
        </aside>

        {/* Collapsible Primary Side Bar (Explorer / Search / Tests / Learn) */}
        {sidebarOpen && (
          <aside
            aria-label="Sidebar panel"
            className="w-64 shrink-0 flex flex-col bg-[#f3f3f3] dark:bg-[#181818] border-r border-slate-300 dark:border-[#2b2b2b] overflow-hidden max-md:absolute max-md:left-12 max-md:top-0 max-md:bottom-0 max-md:z-20 max-md:shadow-xl"
          >
            {/* EXPLORER VIEW */}
            {activity === 'explorer' && (
              <>
                <div className="h-9 px-3 flex items-center justify-between border-b border-slate-200 dark:border-[#2b2b2b] shrink-0">
                  <span className="text-xs font-semibold text-slate-700 dark:text-[#bbbbbb]">
                    Explorer
                  </span>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setCreatingFile((v) => !v)}
                      title="New .obs file"
                      aria-label="Create new file"
                      className="p-1 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]"
                    >
                      <FilePlus2 className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => openTab('__welcome__', false)}
                      title="Welcome & Quick Start"
                      aria-label="Open Welcome page"
                      className="p-1 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {creatingFile && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      handleCreateCustomFile();
                    }}
                    className="p-2 border-b border-slate-200 dark:border-[#2b2b2b] bg-white dark:bg-[#252526] flex items-center gap-1.5"
                  >
                    <input
                      type="text"
                      autoFocus
                      value={newFileName}
                      onChange={(e) => setNewFileName(e.target.value)}
                      placeholder="my_app.obs"
                      className="flex-1 min-w-0 px-2 py-1 text-xs font-mono rounded bg-slate-50 dark:bg-[#1e1e1e] border border-[#0078d4] text-slate-900 dark:text-white focus:outline-none"
                    />
                    <button
                      type="submit"
                      className="px-2 py-1 text-xs rounded bg-[#0078d4] text-white shrink-0"
                    >
                      Add
                    </button>
                  </form>
                )}

                <div className="flex-1 overflow-y-auto py-1.5">
                  {FOLDER_META.map((folder) => {
                    const folderFiles = files.filter((f) => f.folder === folder.id);
                    if (folder.id === 'my-files' && folderFiles.length === 0) return null;
                    const isOpen = expandedFolders[folder.id] ?? true;

                    return (
                      <div key={folder.id} className="mb-1">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedFolders((prev) => ({
                              ...prev,
                              [folder.id]: !isOpen,
                            }))
                          }
                          className="w-full px-2 py-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-[#cccccc] hover:bg-slate-200/70 dark:hover:bg-[#2a2d2e]"
                        >
                          {isOpen ? (
                            <ChevronDown className="w-3.5 h-3.5 shrink-0 text-slate-500" />
                          ) : (
                            <ChevronRight className="w-3.5 h-3.5 shrink-0 text-slate-500" />
                          )}
                          <span className="truncate">{folder.label}</span>
                          <span className="ml-auto text-[11px] font-mono tabular-nums text-slate-400 dark:text-[#6e7681]">
                            {folderFiles.length}
                          </span>
                        </button>

                        {isOpen && (
                          <div className="mt-0.5">
                            {folderFiles.map((file) => {
                              const isSelected = activeTabId === file.id;
                              const isDirty = file.source !== file.originalSource;
                              return (
                                <div
                                  key={file.id}
                                  onClick={() => openTab(file.id)}
                                  role="button"
                                  tabIndex={0}
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter' || e.key === ' ') {
                                      e.preventDefault();
                                      openTab(file.id);
                                    }
                                  }}
                                  className={`group pl-6 pr-2.5 py-1.5 flex items-center justify-between gap-2 text-xs cursor-pointer transition-colors ${
                                    isSelected
                                      ? 'bg-[#0078d4]/15 dark:bg-[#37373d] text-slate-950 dark:text-white font-medium'
                                      : 'text-slate-700 dark:text-[#cccccc] hover:bg-slate-200/70 dark:hover:bg-[#2a2d2e]'
                                  }`}
                                >
                                  <div className="flex items-center gap-2 min-w-0">
                                    <FileCode2 className="w-3.5 h-3.5 shrink-0 text-[#0078d4] dark:text-[#4fc1ff]" />
                                    <span className="font-mono truncate">{file.filename}</span>
                                  </div>
                                  <div className="flex items-center gap-1 shrink-0">
                                    {isDirty && (
                                      <span
                                        title="Modified"
                                        className="text-[#0078d4] dark:text-[#4fc1ff] text-xs leading-none"
                                      >
                                        ●
                                      </span>
                                    )}
                                    {file.isCustom && (
                                      <button
                                        type="button"
                                        onClick={(e) => handleDeleteCustomFile(file.id, e)}
                                        title="Delete file"
                                        className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-slate-300 dark:hover:bg-[#444444] text-slate-500 dark:text-[#cccccc]"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                      </button>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {/* Friendly 1-file explanation footer inside Explorer */}
                {activeFile && (
                  <div className="p-3 border-t border-slate-200 dark:border-[#2b2b2b] bg-[#ececec] dark:bg-[#1f1f1f] space-y-1 shrink-0">
                    <div className="text-[11px] font-semibold text-slate-800 dark:text-[#e5e5e5] truncate">
                      {activeFile.title}
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-[#969696] leading-snug line-clamp-3">
                      {activeFile.description}
                    </p>
                  </div>
                )}
              </>
            )}

            {/* SEARCH VIEW */}
            {activity === 'search' && (
              <>
                <div className="h-9 px-3 flex items-center border-b border-slate-200 dark:border-[#2b2b2b] shrink-0">
                  <span className="text-xs font-semibold text-slate-700 dark:text-[#bbbbbb]">
                    Search
                  </span>
                </div>
                <div className="p-2.5 border-b border-slate-200 dark:border-[#2b2b2b]">
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search across .obs files..."
                    className="w-full px-2.5 py-1.5 text-xs rounded bg-white dark:bg-[#252526] border border-slate-300 dark:border-[#3c3c3c] text-slate-900 dark:text-white focus:outline-none focus:border-[#0078d4]"
                  />
                </div>
                <div className="flex-1 overflow-y-auto py-1">
                  {!searchQuery.trim() ? (
                    <div className="px-3 py-6 text-xs text-slate-500 dark:text-[#858585]">
                      Type any keyword, variable, or function name (e.g., <code className="font-mono">print</code>,{' '}
                      <code className="font-mono">world</code>, <code className="font-mono">tensor</code>) to find it across all files.
                    </div>
                  ) : searchMatches.length === 0 ? (
                    <div className="px-3 py-6 text-xs text-slate-500 dark:text-[#858585]">
                      No matches found for &ldquo;{searchQuery}&rdquo;.
                    </div>
                  ) : (
                    searchMatches.map((m, idx) => (
                      <button
                        key={`${m.fileId}-${m.line}-${idx}`}
                        type="button"
                        onClick={() => {
                          openTab(m.fileId);
                          requestAnimationFrame(() => handleJumpToLine(m.line));
                        }}
                        className="w-full px-3 py-2 text-left hover:bg-slate-200/70 dark:hover:bg-[#2a2d2e] border-b border-slate-200/60 dark:border-[#252526]"
                      >
                        <div className="flex items-center justify-between text-[11px] font-mono">
                          <span className="text-[#0078d4] dark:text-[#4fc1ff] truncate">
                            {m.filename}
                          </span>
                          <span className="text-slate-400 tabular-nums shrink-0">Ln {m.line}</span>
                        </div>
                        <div className="text-xs font-mono text-slate-700 dark:text-[#cccccc] truncate mt-0.5">
                          {m.text}
                        </div>
                      </button>
                    ))
                  )}
                </div>
              </>
            )}

            {/* TESTS VIEW */}
            {activity === 'tests' && (
              <>
                <div className="h-9 px-3 flex items-center justify-between border-b border-slate-200 dark:border-[#2b2b2b] shrink-0">
                  <span className="text-xs font-semibold text-slate-700 dark:text-[#bbbbbb]">
                    Testing
                  </span>
                  <button
                    type="button"
                    onClick={() => setTestResults(runAutomatedCompilerTestSuite())}
                    title="Re-run compiler tests"
                    className="p-1 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]"
                  >
                    <Play className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="p-3 border-b border-slate-200 dark:border-[#2b2b2b] space-y-2">
                  <div className="text-xs font-mono tabular-nums text-emerald-700 dark:text-emerald-400 font-medium">
                    {testsPassed} / {testResults.length} compiler tests passed
                  </div>
                  <button
                    type="button"
                    onClick={() => openTab('__tests__', false)}
                    className="w-full py-1.5 px-3 rounded bg-[#0078d4] hover:bg-[#106ebe] text-white text-xs font-medium transition-colors"
                  >
                    Open Full Test Runner
                  </button>
                </div>
                <div className="flex-1 overflow-y-auto py-1">
                  {testResults.map((tc) => (
                    <div
                      key={tc.id}
                      className="px-3 py-1.5 flex items-center justify-between gap-2 text-xs hover:bg-slate-200/60 dark:hover:bg-[#2a2d2e]"
                    >
                      <span className="font-mono text-slate-700 dark:text-[#cccccc] truncate">
                        {tc.name}
                      </span>
                      <span
                        className={`font-mono text-[11px] shrink-0 ${
                          tc.passed
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : 'text-red-600 dark:text-red-400'
                        }`}
                      >
                        {tc.passed ? 'PASS' : 'FAIL'}
                      </span>
                    </div>
                  ))}
                </div>
              </>
            )}

            {/* LEARN & DOCS VIEW */}
            {activity === 'learn' && (
              <>
                <div className="h-9 px-3 flex items-center border-b border-slate-200 dark:border-[#2b2b2b] shrink-0">
                  <span className="text-xs font-semibold text-slate-700 dark:text-[#bbbbbb]">
                    Learn OBSTACLE
                  </span>
                </div>
                <div className="flex-1 overflow-y-auto p-3 space-y-4">
                  <div className="space-y-1">
                    <button
                      type="button"
                      onClick={() => openTab('__welcome__', false)}
                      className="w-full px-2.5 py-2 rounded text-left text-xs flex items-center gap-2 text-slate-700 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]"
                    >
                      <Sparkles className="w-4 h-4 text-[#0078d4] dark:text-[#4fc1ff]" />
                      <span>Welcome & Quick Start</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => openTab('__guide__', false)}
                      className="w-full px-2.5 py-2 rounded text-left text-xs flex items-center gap-2 text-slate-700 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]"
                    >
                      <BookOpen className="w-4 h-4 text-[#0078d4] dark:text-[#4fc1ff]" />
                      <span>Language Guide & EBNF</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => openTab('__roadmap__', false)}
                      className="w-full px-2.5 py-2 rounded text-left text-xs flex items-center gap-2 text-slate-700 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]"
                    >
                      <MapIcon className="w-4 h-4 text-[#0078d4] dark:text-[#4fc1ff]" />
                      <span>Architecture Roadmap</span>
                    </button>
                  </div>

                  <div className="pt-3 border-t border-slate-200 dark:border-[#2b2b2b] space-y-2.5">
                    <div className="text-xs font-semibold text-slate-700 dark:text-[#bbbbbb]">
                      Click to Try a Snippet
                    </div>
                    {QUICK_SNIPPETS.map((snip) => (
                      <button
                        key={snip.id}
                        type="button"
                        onClick={() => handleCreateCustomFile(`${snip.id}_try.obs`, snip.code)}
                        className="w-full text-left p-2.5 rounded border border-slate-200 dark:border-[#2b2b2b] bg-white dark:bg-[#252526] hover:border-[#0078d4] transition-colors space-y-1"
                      >
                        <div className="text-xs font-medium text-slate-900 dark:text-white">
                          {snip.title}
                        </div>
                        <div className="text-[11px] text-slate-500 dark:text-[#969696] leading-snug">
                          {snip.summary}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
          </aside>
        )}

        {/* Main Center Workspace: Editor Tabs + Code Editor / Docs + Bottom Resizable Panel */}
        <main className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden bg-white dark:bg-[#1e1e1e]">
          {/* VS Code Editor Tab Strip + Inline File Actions */}
          <div className="h-9 shrink-0 flex items-center justify-between bg-[#ececec] dark:bg-[#181818] border-b border-slate-200 dark:border-[#2b2b2b]">
            <div className="flex items-center h-full overflow-x-auto min-w-0">
              {openTabs.map((tabId) => {
                const isActive = activeTabId === tabId;
                const file = isSpecialTab(tabId) ? null : files.find((f) => f.id === tabId);
                const label = file
                  ? file.filename
                  : isSpecialTab(tabId)
                  ? SPECIAL_TABS[tabId].label
                  : tabId;
                const isDirty = file ? file.source !== file.originalSource : false;

                return (
                  <div
                    key={tabId}
                    role="tab"
                    tabIndex={0}
                    aria-selected={isActive}
                    onClick={() => openTab(tabId)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        openTab(tabId);
                      }
                    }}
                    className={`group h-full px-3 flex items-center gap-2 text-xs cursor-pointer border-r border-slate-200 dark:border-[#2b2b2b] whitespace-nowrap shrink-0 transition-colors border-t-2 ${
                      isActive
                        ? 'bg-white dark:bg-[#1e1e1e] text-slate-950 dark:text-white border-t-[#0078d4] font-medium'
                        : 'bg-[#ececec] dark:bg-[#181818] text-slate-600 dark:text-[#969696] border-t-transparent hover:bg-slate-200/70 dark:hover:bg-[#252526]'
                    }`}
                  >
                    {file ? (
                      <FileCode2 className="w-3.5 h-3.5 text-[#0078d4] dark:text-[#4fc1ff] shrink-0" />
                    ) : (
                      <BookOpen className="w-3.5 h-3.5 text-slate-500 dark:text-[#858585] shrink-0" />
                    )}
                    <span className={file ? 'font-mono' : ''}>{label}</span>
                    {isDirty && (
                      <span className="text-[#0078d4] dark:text-[#4fc1ff] text-[10px]">●</span>
                    )}
                    <button
                      type="button"
                      onClick={(e) => closeTab(tabId, e)}
                      aria-label={`Close ${label}`}
                      className="p-0.5 rounded opacity-60 group-hover:opacity-100 hover:bg-slate-300 dark:hover:bg-[#37373d]"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                );
              })}
            </div>

            {/* Clean Editor Utility Actions (only when editing a .obs file) */}
            {activeFile && (
              <div className="flex items-center gap-1 px-2 shrink-0 border-l border-slate-200 dark:border-[#2b2b2b] h-full">
                {savedNotice && (
                  <span className="text-[11px] text-emerald-700 dark:text-emerald-400 mr-1 whitespace-nowrap">
                    Saved
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => handleRunCliCommand('fmt')}
                  title="Format code (obs fmt)"
                  className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
                >
                  <Wand2 className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => handleRunCliCommand('check')}
                  title="Type check (obs check)"
                  className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={handleCopyCode}
                  title="Copy source code"
                  className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
                >
                  {copiedNotice ? (
                    <Check className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                </button>
                {activeFile.source !== activeFile.originalSource && (
                  <button
                    type="button"
                    onClick={handleResetActiveFile}
                    title="Reset file to original"
                    className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Editor Breadcrumb Bar (for .obs files) */}
          {activeFile && (
            <div className="h-7 shrink-0 px-4 flex items-center justify-between gap-4 text-[11px] bg-white dark:bg-[#1e1e1e] border-b border-slate-100 dark:border-[#262626] text-slate-500 dark:text-[#8c95a6]">
              <div className="flex items-center gap-1.5 font-mono truncate">
                <span>obstacle</span>
                <span aria-hidden="true">›</span>
                <span>{activeFile.folder}</span>
                <span aria-hidden="true">›</span>
                <span className="text-slate-900 dark:text-[#e5e5e5]">{activeFile.filename}</span>
              </div>
              <div className="hidden lg:block truncate max-w-md">{activeFile.title}</div>
            </div>
          )}

          {/* Active Editor Viewport */}
          <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
            {activeFile ? (
              <CodeEditor
                value={activeFile.source}
                onChange={handleUpdateSource}
                diagnostics={report.diagnostics}
                activeLine={cursorPos.line}
                jumpToLineRequest={jumpRequest}
                onCursorChange={(line, column) => setCursorPos({ line, column })}
                onRunShortcut={handleRunActiveFile}
                onSaveShortcut={handleSaveShortcut}
              />
            ) : activeTabId === '__guide__' ? (
              <GuideView
                onTrySnippet={(fname, code) => handleCreateCustomFile(fname, code)}
              />
            ) : activeTabId === '__tests__' ? (
              <TestsView
                results={testResults}
                onRerunTests={() => setTestResults(runAutomatedCompilerTestSuite())}
                onLoadExample={(id) => openTab(id)}
              />
            ) : activeTabId === '__roadmap__' ? (
              <RoadmapView />
            ) : (
              <WelcomeView
                onNewFile={() => {
                  setActivity('explorer');
                  setSidebarOpen(true);
                  setCreatingFile(true);
                }}
                onOpenExample={(id) => openTab(id)}
                onTrySnippet={(fname, code) => handleCreateCustomFile(fname, code)}
                onOpenGuide={() => openTab('__guide__', false)}
                onOpenTests={() => openTab('__tests__', false)}
              />
            )}
          </div>

          {/* Resizable VS Code Bottom Panel */}
          {panelOpen && (
            <BottomPanel
              report={report}
              activeTab={panelTab}
              onSelectTab={setPanelTab}
              cliOutput={cliOutput}
              onClearCliOutput={() => setCliOutput(null)}
              onRunProgram={handleRunActiveFile}
              onRunCliCommand={handleRunCliCommand}
              onJumpToLine={handleJumpToLine}
              height={panelHeight}
              isMaximized={panelMaximized}
              onToggleMaximize={() => setPanelMaximized((m) => !m)}
              onClose={() => setPanelOpen(false)}
              onStartResize={handleStartResize}
            />
          )}
        </main>
      </div>

      {/* Authentic VS Code Status Bar (Real Editor State Only) */}
      <footer className="h-6 shrink-0 px-3 flex items-center justify-between gap-4 bg-[#0078d4] text-white text-[11px] font-mono tabular-nums z-30">
        <div className="flex items-center gap-4 min-w-0">
          <button
            type="button"
            onClick={() => {
              setPanelOpen(true);
              setPanelTab('problems');
            }}
            className="flex items-center gap-1.5 hover:bg-white/15 px-1.5 py-0.5 rounded transition-colors whitespace-nowrap shrink-0"
          >
            {report.diagnostics.length > 0 ? (
              <AlertCircle className="w-3.5 h-3.5" />
            ) : (
              <CheckCircle2 className="w-3.5 h-3.5" />
            )}
            <span>
              {report.diagnostics.length}{' '}
              {report.diagnostics.length === 1 ? 'Error' : 'Errors'}
            </span>
          </button>

          <button
            type="button"
            onClick={() => openTab('__tests__', false)}
            className="hidden sm:flex items-center gap-1 hover:bg-white/15 px-1.5 py-0.5 rounded transition-colors whitespace-nowrap shrink-0"
          >
            <span>
              Tests {testsPassed}/{testResults.length}
            </span>
          </button>
        </div>

        <div className="flex items-center gap-4 shrink-0">
          {activeFile && (
            <>
              <span className="whitespace-nowrap">
                Ln {cursorPos.line}, Col {cursorPos.column}
              </span>
              <span className="hidden sm:inline whitespace-nowrap">Spaces: 4</span>
            </>
          )}
          <span className="whitespace-nowrap">OBSTACLE (.obs)</span>
          <button
            type="button"
            onClick={() => setPanelOpen((o) => !o)}
            className="hover:bg-white/15 px-1.5 py-0.5 rounded transition-colors whitespace-nowrap"
          >
            {panelOpen ? 'Hide Output' : 'Show Output'}
          </button>
        </div>
      </footer>

      {/* VS Code Quick Open & Command Palette */}
      <CommandPalette
        isOpen={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        items={commandItems}
        isDark={isDark}
      />
    </div>
  );
}
