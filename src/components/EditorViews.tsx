import React, { useState, useEffect } from 'react';
import {
  FilePlus2,
  Play,
  BookOpen,
  FlaskConical,
  FileCode2,
  ArrowRight,
  RefreshCw,
} from 'lucide-react';
import { AutomatedTestCaseResult } from '../obstacle/types';
import { EXAMPLE_PROGRAMS, FORMAL_EBNF_GRAMMAR, MILESTONE_ROADMAP } from '../obstacle/specs';

export interface E2EAuditRow {
  id: string;
  category: string;
  command: string;
  exitCode: number;
  expectedExitCode: number;
  output: string;
  passed: boolean;
}

export const QUICK_SNIPPETS: Array<{
  id: string;
  title: string;
  summary: string;
  code: string;
}> = [
  {
    id: 'variables',
    title: 'Variables & Constants',
    summary: 'Use let/store for fixed values and mut/change for values that update.',
    code: `module VariablesGuide

let language: String = "OBSTACLE"
mut score: Int = 10
score += 25
print(language + " score: " + str(score))
`,
  },
  {
    id: 'functions',
    title: 'Functions & Loops',
    summary: 'Define typed functions with fn and loop over ranges using clean 4-space indentation.',
    code: `module FunctionsGuide

fn square(n: Int) -> Int:
    return n * n

for i in range(1, 5):
    print(str(i) + " squared = " + str(square(i)))
`,
  },
  {
    id: 'tensors',
    title: 'AI Tensors & Math',
    summary: 'Built-in Tensor literals with elementwise math and dot products (@).',
    code: `module TensorGuide

let inputs: Tensor = tensor([1.0, 2.0, 3.0])
let weights: Tensor = tensor([2.0, 3.0, 4.0])
print("Dot product: " + str(inputs @ weights))
`,
  },
  {
    id: 'world',
    title: 'Game World & AGI Agent',
    summary: 'Declare worlds, AI agents, and autonomous NPCs directly in OBSTACLE syntax.',
    code: EXAMPLE_PROGRAMS[0].source,
  },
];

interface WelcomeViewProps {
  onNewFile: () => void;
  onOpenExample: (exampleId: string) => void;
  onTrySnippet: (title: string, code: string) => void;
  onOpenGuide: () => void;
  onOpenTests: () => void;
}

export const WelcomeView: React.FC<WelcomeViewProps> = ({
  onNewFile,
  onOpenExample,
  onTrySnippet,
  onOpenGuide,
  onOpenTests,
}) => {
  const starterExamples = [
    EXAMPLE_PROGRAMS.find((e) => e.id === 'hello'),
    EXAMPLE_PROGRAMS.find((e) => e.id === 'v1-showcase'),
    EXAMPLE_PROGRAMS.find((e) => e.id === 'agi-world-simulation'),
    EXAMPLE_PROGRAMS.find((e) => e.id === 'tensor-intelligence'),
    EXAMPLE_PROGRAMS.find((e) => e.id === 'factorial'),
  ].filter(Boolean);

  return (
    <div className="h-full overflow-y-auto bg-white dark:bg-[#1e1e1e] px-8 py-10">
      <div className="max-w-4xl mx-auto space-y-10">
        {/* Hero Intro */}
        <div className="space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white font-display">
            OBSTACLE Studio
          </h1>
          <p className="text-sm text-slate-600 dark:text-[#9da5b4] max-w-2xl leading-relaxed">
            Write, run, and understand OBSTACLE (<code className="font-mono">.obs</code>) programs
            in a familiar VS Code workspace. Pick any file on the left or start from a quick
            example below.
          </p>
        </div>

        {/* Two-Column VS Code Start & Walkthrough Layout */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-10">
          {/* Start Actions & Examples */}
          <div className="space-y-6">
            <div className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-[#e5e5e5]">Start</h2>
              <div className="space-y-1.5">
                <button
                  type="button"
                  onClick={onNewFile}
                  className="flex items-center gap-2.5 text-sm text-[#0078d4] dark:text-[#4fc1ff] hover:underline"
                >
                  <FilePlus2 className="w-4 h-4 shrink-0" />
                  <span>New .obs File</span>
                </button>
                <button
                  type="button"
                  onClick={onOpenGuide}
                  className="flex items-center gap-2.5 text-sm text-[#0078d4] dark:text-[#4fc1ff] hover:underline"
                >
                  <BookOpen className="w-4 h-4 shrink-0" />
                  <span>Read OBSTACLE Language Guide</span>
                </button>
                <button
                  type="button"
                  onClick={onOpenTests}
                  className="flex items-center gap-2.5 text-sm text-[#0078d4] dark:text-[#4fc1ff] hover:underline"
                >
                  <FlaskConical className="w-4 h-4 shrink-0" />
                  <span>Run Automated Compiler Tests</span>
                </button>
              </div>
            </div>

            <div className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-[#e5e5e5]">
                Ready-to-Run Examples
              </h2>
              <div className="divide-y divide-slate-200 dark:divide-[#2b2b2b] border-t border-b border-slate-200 dark:border-[#2b2b2b]">
                {starterExamples.map((ex) => {
                  if (!ex) return null;
                  return (
                    <button
                      key={ex.id}
                      type="button"
                      onClick={() => onOpenExample(ex.id)}
                      className="w-full py-2.5 flex items-center justify-between gap-3 text-left hover:bg-slate-50 dark:hover:bg-[#252526] px-2 -mx-2 rounded transition-colors"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <FileCode2 className="w-4 h-4 text-[#0078d4] dark:text-[#4fc1ff] shrink-0" />
                        <div className="min-w-0">
                          <div className="text-xs font-mono font-medium text-slate-900 dark:text-[#e5e5e5] truncate">
                            {ex.filename}
                          </div>
                          <div className="text-xs text-slate-500 dark:text-[#8c95a6] truncate">
                            {ex.title}
                          </div>
                        </div>
                      </div>
                      <ArrowRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* 30-Second Interactive Cheatsheet */}
          <div className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-[#e5e5e5]">
              Learn OBSTACLE in 30 Seconds
            </h2>
            <div className="space-y-3">
              {QUICK_SNIPPETS.map((snip) => (
                <div
                  key={snip.id}
                  className="p-4 rounded-md border border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526]/70 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-slate-900 dark:text-white">
                      {snip.title}
                    </div>
                    <button
                      type="button"
                      onClick={() => onTrySnippet(`${snip.id}_demo.obs`, snip.code)}
                      className="flex items-center gap-1 text-xs font-medium text-[#0078d4] dark:text-[#4fc1ff] hover:underline whitespace-nowrap shrink-0"
                    >
                      <Play className="w-3 h-3" />
                      <span>Try in Editor</span>
                    </button>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-[#9da5b4] leading-relaxed">
                    {snip.summary}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Keyboard Shortcuts Summary */}
        <div className="pt-6 border-t border-slate-200 dark:border-[#2b2b2b] flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-500 dark:text-[#858585]">
          <span>
            <kbd className="font-mono text-slate-700 dark:text-[#cccccc]">Ctrl/Cmd + Enter</kbd> Run
            current file
          </span>
          <span>
            <kbd className="font-mono text-slate-700 dark:text-[#cccccc]">Ctrl/Cmd + K</kbd> Quick
            Open & Commands
          </span>
          <span>
            <kbd className="font-mono text-slate-700 dark:text-[#cccccc]">Ctrl/Cmd + S</kbd> Save
            changes
          </span>
          <span>
            <kbd className="font-mono text-slate-700 dark:text-[#cccccc]">Tab</kbd> Indent 4 spaces
          </span>
        </div>
      </div>
    </div>
  );
};

interface GuideViewProps {
  onTrySnippet: (filename: string, code: string) => void;
}

export const GuideView: React.FC<GuideViewProps> = ({ onTrySnippet }) => {
  const [section, setSection] = useState<'quickstart' | 'types' | 'lexical' | 'grammar'>(
    'quickstart'
  );

  return (
    <div className="h-full overflow-y-auto bg-white dark:bg-[#1e1e1e] px-6 py-6">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-200 dark:border-[#2b2b2b]">
          <div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white font-display">
              OBSTACLE Language Guide & Reference
            </h1>
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-[#969696] mt-1">
              <span>File Extension: .obs</span>
              <span aria-hidden="true">·</span>
              <span>Indentation: 4 spaces</span>
              <span aria-hidden="true">·</span>
              <span>Static Types & OBIR VM</span>
            </div>
          </div>

          <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-[#252526] border border-slate-200 dark:border-[#3c3c3c] rounded-md">
            {(
              [
                { id: 'quickstart', label: 'Quick Start' },
                { id: 'types', label: 'Types' },
                { id: 'lexical', label: 'Syntax Rules' },
                { id: 'grammar', label: 'EBNF Grammar' },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSection(item.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  section === item.id
                    ? 'bg-white dark:bg-[#37373d] text-slate-900 dark:text-white shadow-xs'
                    : 'text-slate-600 dark:text-[#9da5b4] hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        {section === 'quickstart' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {QUICK_SNIPPETS.map((snip) => (
              <div
                key={snip.id}
                className="border border-slate-200 dark:border-[#2b2b2b] rounded-md overflow-hidden flex flex-col"
              >
                <div className="flex items-center justify-between px-4 py-3 bg-[#f8f8f8] dark:bg-[#252526] border-b border-slate-200 dark:border-[#2b2b2b]">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                      {snip.title}
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-[#969696] mt-0.5">
                      {snip.summary}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onTrySnippet(`${snip.id}_guide.obs`, snip.code)}
                    className="px-3 py-1.5 text-xs font-medium rounded bg-[#0078d4] hover:bg-[#106ebe] text-white transition-colors whitespace-nowrap shrink-0"
                  >
                    Try It
                  </button>
                </div>
                <pre className="p-4 text-xs font-mono text-slate-800 dark:text-[#d4d4d4] bg-white dark:bg-[#181818] overflow-x-auto leading-relaxed flex-1">
                  {snip.code.trim()}
                </pre>
              </div>
            ))}
          </div>
        )}

        {section === 'types' && (
          <div className="border border-slate-200 dark:border-[#2b2b2b] rounded-md overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                  <th className="py-3 px-4 font-medium">Type</th>
                  <th className="py-3 px-4 font-medium">Category</th>
                  <th className="py-3 px-4 font-medium">Behavior</th>
                  <th className="py-3 px-4 font-medium">Example</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                <tr>
                  <td className="py-3 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] font-semibold">
                    Int, Int32, Int64
                  </td>
                  <td className="py-3 px-4 text-slate-700 dark:text-[#cccccc]">Whole Numbers</td>
                  <td className="py-3 px-4 text-slate-600 dark:text-[#9da5b4]">
                    Exact signed integer math; converts cleanly with str(x)
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-800 dark:text-[#d4d4d4]">
                    let count: Int = 1_000
                  </td>
                </tr>
                <tr>
                  <td className="py-3 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] font-semibold">
                    Float32, Float64
                  </td>
                  <td className="py-3 px-4 text-slate-700 dark:text-[#cccccc]">Decimal Numbers</td>
                  <td className="py-3 px-4 text-slate-600 dark:text-[#9da5b4]">
                    IEEE-754 decimals and scientific notation (2.5e-3)
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-800 dark:text-[#d4d4d4]">
                    let lr: Float64 = 0.001
                  </td>
                </tr>
                <tr>
                  <td className="py-3 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] font-semibold">
                    String / Text, Bool, Void
                  </td>
                  <td className="py-3 px-4 text-slate-700 dark:text-[#cccccc]">Core Scalars</td>
                  <td className="py-3 px-4 text-slate-600 dark:text-[#9da5b4]">
                    Strong typing prevents accidental string + number bugs
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-800 dark:text-[#d4d4d4]">
                    store name: Text = "OBSTACLE"
                  </td>
                </tr>
                <tr>
                  <td className="py-3 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] font-semibold">
                    List[T]
                  </td>
                  <td className="py-3 px-4 text-slate-700 dark:text-[#cccccc]">Collections</td>
                  <td className="py-3 px-4 text-slate-600 dark:text-[#9da5b4]">
                    Ordered typed lists with range and loop iteration
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-800 dark:text-[#d4d4d4]">
                    let items: List[Int] = [1, 2, 3]
                  </td>
                </tr>
                <tr>
                  <td className="py-3 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] font-semibold">
                    Tensor
                  </td>
                  <td className="py-3 px-4 text-slate-700 dark:text-[#cccccc]">AI Primitive</td>
                  <td className="py-3 px-4 text-slate-600 dark:text-[#9da5b4]">
                    Elementwise math (+, -, *, /) and dot contraction (@)
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-800 dark:text-[#d4d4d4]">
                    let w: Tensor = tensor([1.0, 2.0])
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        )}

        {section === 'lexical' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-5 rounded-md border border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526]/60 space-y-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Clean Indentation Blocks
              </h2>
              <p className="text-xs text-slate-600 dark:text-[#9da5b4] leading-relaxed">
                OBSTACLE uses clear 4-space indentation blocks after <code className="font-mono">:</code>{' '}
                (no stray semicolons needed), making programs easy to read at a glance.
              </p>
              <ul className="space-y-2 text-xs text-slate-600 dark:text-[#cccccc] list-disc pl-5">
                <li>Use 4 spaces for every nested block level.</li>
                <li>Press Tab in the editor to indent automatically, Shift+Tab to outdent.</li>
                <li>Comments begin with <code className="font-mono">#</code>.</li>
              </ul>
            </div>

            <div className="p-5 rounded-md border border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526]/60 space-y-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Core Keywords & Operators
              </h2>
              <div className="space-y-2.5 text-xs">
                <div>
                  <div className="font-medium text-slate-800 dark:text-[#e5e5e5]">
                    Declarations & Control
                  </div>
                  <div className="font-mono text-[#0078d4] dark:text-[#4fc1ff] mt-1">
                    module, import, fn, action, let, mut, store, change, seal, if, elif, else, when,
                    otherwise, for, in, while, return, match
                  </div>
                </div>
                <div>
                  <div className="font-medium text-slate-800 dark:text-[#e5e5e5]">
                    AI, Agents & Worlds
                  </div>
                  <div className="font-mono text-emerald-700 dark:text-emerald-400 mt-1">
                    world, agent, npc, entity, network, tensor, grad, borrow, release
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {section === 'grammar' && (
          <pre className="p-5 rounded-md bg-[#f8f8f8] dark:bg-[#141414] border border-slate-200 dark:border-[#2b2b2b] text-xs font-mono text-slate-800 dark:text-[#d4d4d4] overflow-x-auto leading-relaxed">
            {FORMAL_EBNF_GRAMMAR}
          </pre>
        )}
      </div>
    </div>
  );
};

interface TestsViewProps {
  results: AutomatedTestCaseResult[];
  onRerunTests: () => void;
  onLoadExample: (exampleId: string) => void;
}

export const TestsView: React.FC<TestsViewProps> = ({
  results,
  onRerunTests,
  onLoadExample,
}) => {
  const [suiteFilter, setSuiteFilter] = useState<string>('ALL');
  const [e2eRows, setE2eRows] = useState<E2EAuditRow[]>([]);
  const [loadingE2E, setLoadingE2E] = useState(false);

  const runLivePythonCliAudit = async () => {
    setLoadingE2E(true);
    try {
      const resp = await fetch('/api/obs/e2e-audit');
      if (resp.ok) {
        const data = await resp.json();
        if (Array.isArray(data.results)) {
          setE2eRows(data.results);
        }
      }
    } catch {
      // Offline / Android APK mode gracefully falls back to built-in unit suite
    } finally {
      setLoadingE2E(false);
    }
  };

  useEffect(() => {
    runLivePythonCliAudit();
  }, []);

  const passedCount = results.filter((r) => r.passed).length;
  const e2ePassedCount = e2eRows.filter((r) => r.passed).length;

  const suites = [
    { id: 'ALL', label: `Built-in Compiler Tests (${passedCount}/${results.length})` },
    ...(e2eRows.length > 0
      ? [{ id: 'E2E_CLI', label: `Server CLI Audit (${e2ePassedCount}/${e2eRows.length})` }]
      : []),
    { id: 'Lexer (Milestone 2)', label: 'Lexer' },
    { id: 'Parser & AST (Milestone 3)', label: 'Parser' },
    { id: 'Static Type System (Milestone 5)', label: 'Type Checker' },
    { id: 'Interpreter & Acceptance (Milestone 4)', label: 'Runtime VM' },
  ];

  const filtered =
    suiteFilter === 'ALL' ? results : results.filter((r) => r.suite === suiteFilter);

  return (
    <div className="h-full overflow-y-auto bg-white dark:bg-[#1e1e1e] px-6 py-6">
      <div className="max-w-6xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-200 dark:border-[#2b2b2b]">
          <div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white font-display">
              Test Runner
            </h1>
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-[#969696] mt-1 font-mono tabular-nums">
              <span className="text-emerald-700 dark:text-emerald-400 font-medium">
                {passedCount}/{results.length} compiler tests passing
              </span>
              {e2eRows.length > 0 && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>
                    {e2ePassedCount}/{e2eRows.length} CLI audit checks passing
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onLoadExample('factorial')}
              className="px-3 py-1.5 text-xs font-medium rounded border border-slate-300 dark:border-[#3c3c3c] text-slate-700 dark:text-[#cccccc] hover:bg-slate-100 dark:hover:bg-[#2a2d2e] transition-colors whitespace-nowrap shrink-0"
            >
              Open factorial.obs
            </button>
            <button
              type="button"
              onClick={() => {
                onRerunTests();
                runLivePythonCliAudit();
              }}
              className="flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded bg-[#0078d4] hover:bg-[#106ebe] text-white transition-colors whitespace-nowrap shrink-0"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingE2E ? 'animate-spin' : ''}`} />
              <span>Run All Tests</span>
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {suites.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => setSuiteFilter(s.id)}
              className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                suiteFilter === s.id
                  ? 'bg-[#0078d4] text-white'
                  : 'bg-slate-100 dark:bg-[#252526] text-slate-700 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e]'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        {suiteFilter === 'E2E_CLI' ? (
          <div className="border border-slate-200 dark:border-[#2b2b2b] rounded-md overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                  <th className="py-2.5 px-4 font-medium">Status</th>
                  <th className="py-2.5 px-4 font-medium">Category</th>
                  <th className="py-2.5 px-4 font-medium">Command</th>
                  <th className="py-2.5 px-4 font-medium text-right">Exit</th>
                  <th className="py-2.5 px-4 font-medium">Output</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                {e2eRows.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/50 align-top">
                    <td className="py-2.5 px-4 font-mono font-semibold whitespace-nowrap">
                      <span
                        className={
                          row.passed
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : 'text-red-600 dark:text-red-400'
                        }
                      >
                        {row.passed ? 'PASS' : 'FAIL'}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-slate-800 dark:text-[#e5e5e5] whitespace-nowrap">
                      {row.category}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] whitespace-nowrap">
                      {row.command}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono tabular-nums text-slate-600 dark:text-[#cccccc] whitespace-nowrap">
                      {row.exitCode}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-slate-700 dark:text-[#cccccc] whitespace-pre-wrap">
                      {row.output}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="border border-slate-200 dark:border-[#2b2b2b] rounded-md overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                  <th className="py-2.5 px-4 font-medium">Result</th>
                  <th className="py-2.5 px-4 font-medium">Suite</th>
                  <th className="py-2.5 px-4 font-medium">Test Name</th>
                  <th className="py-2.5 px-4 font-medium">Assertion</th>
                  <th className="py-2.5 px-4 font-medium">Output</th>
                  <th className="py-2.5 px-4 font-medium text-right">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                {filtered.map((tc) => (
                  <tr key={tc.id} className="hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/50">
                    <td className="py-2.5 px-4 font-mono font-semibold whitespace-nowrap">
                      <span
                        className={
                          tc.passed
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : 'text-red-600 dark:text-red-400'
                        }
                      >
                        {tc.passed ? 'PASS' : 'FAIL'}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-slate-600 dark:text-[#9da5b4] whitespace-nowrap">
                      {tc.suite}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[#0078d4] dark:text-[#4fc1ff] whitespace-nowrap">
                      {tc.name}
                    </td>
                    <td className="py-2.5 px-4 text-slate-700 dark:text-[#cccccc]">
                      {tc.assertionSummary}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-slate-700 dark:text-[#cccccc]">
                      {tc.actualOutput}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono tabular-nums text-slate-500 dark:text-[#858585] whitespace-nowrap">
                      {tc.durationMs} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export const RoadmapView: React.FC = () => {
  return (
    <div className="h-full overflow-y-auto bg-white dark:bg-[#1e1e1e] px-6 py-6">
      <div className="max-w-6xl mx-auto space-y-5">
        <div className="pb-4 border-b border-slate-200 dark:border-[#2b2b2b]">
          <h1 className="text-xl font-bold text-slate-900 dark:text-white font-display">
            OBSTACLE Architecture & Roadmap
          </h1>
          <p className="text-xs text-slate-500 dark:text-[#969696] mt-1">
            Progress across the lexer, parser, type checker, OBIR bytecode VM, native Rust/C++
            runtime, and IDE tools.
          </p>
        </div>

        <div className="border border-slate-200 dark:border-[#2b2b2b] rounded-md overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                <th className="py-2.5 px-4 font-medium">Step</th>
                <th className="py-2.5 px-4 font-medium">Subsystem</th>
                <th className="py-2.5 px-4 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium">Modules</th>
                <th className="py-2.5 px-4 font-medium">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
              {MILESTONE_ROADMAP.map((m) => (
                <tr key={m.number} className="hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/50">
                  <td className="py-2.5 px-4 font-mono tabular-nums text-slate-500 dark:text-[#858585] whitespace-nowrap">
                    {String(m.number).padStart(2, '0')}
                  </td>
                  <td className="py-2.5 px-4 font-semibold text-slate-900 dark:text-white whitespace-nowrap">
                    {m.title}
                  </td>
                  <td className="py-2.5 px-4 font-mono whitespace-nowrap">
                    {m.status === 'Completed' && (
                      <span className="text-emerald-700 dark:text-emerald-400 font-semibold">
                        Completed
                      </span>
                    )}
                    {m.status === 'In Progress' && (
                      <span className="text-amber-700 dark:text-amber-300 font-semibold">
                        In Progress
                      </span>
                    )}
                    {m.status === 'Planned' && (
                      <span className="text-slate-400 dark:text-[#6e7681]">Planned</span>
                    )}
                  </td>
                  <td className="py-2.5 px-4 font-mono text-slate-600 dark:text-[#9da5b4]">
                    {m.modulePath}
                  </td>
                  <td className="py-2.5 px-4 text-slate-700 dark:text-[#cccccc]">{m.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
