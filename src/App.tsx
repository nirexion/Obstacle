/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useMemo, useEffect } from 'react';
import {
  compileAndRunObstacle,
  runAutomatedCompilerTestSuite,
} from './obstacle/compiler';
import { EXAMPLE_PROGRAMS } from './obstacle/specs';
import { CompilationReport } from './obstacle/types';
import { InspectorTab, PipelineInspector } from './components/PipelineInspector';
import {
  LanguageSpecView,
  RepositoryMilestonesView,
  TestSuiteView,
} from './components/SpecAndTestsPanel';

type PrimaryView = 'workbench' | 'tests' | 'spec' | 'milestones';

export default function App() {
  const [activeView, setActiveView] = useState<PrimaryView>('workbench');
  const [selectedExampleId, setSelectedExampleId] = useState<string>(EXAMPLE_PROGRAMS[0].id);
  const [filename, setFilename] = useState<string>(EXAMPLE_PROGRAMS[0].filename);
  const [sourceCode, setSourceCode] = useState<string>(EXAMPLE_PROGRAMS[0].source);
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>('execution');
  const [report, setReport] = useState<CompilationReport>(() =>
    compileAndRunObstacle(EXAMPLE_PROGRAMS[0].source, EXAMPLE_PROGRAMS[0].filename)
  );
  const [cliBannerOutput, setCliBannerOutput] = useState<string | null>(null);
  const [testResults, setTestResults] = useState(() => runAutomatedCompilerTestSuite());

  const currentExample = useMemo(
    () => EXAMPLE_PROGRAMS.find((e) => e.id === selectedExampleId) || EXAMPLE_PROGRAMS[0],
    [selectedExampleId]
  );

  const lineCount = useMemo(() => {
    const lines = sourceCode.split('\n').length;
    return Math.max(1, lines);
  }, [sourceCode]);

  const invokePythonBackendCompile = async (
    codeToRun: string,
    fileToRun: string,
    mode: 'run' | 'check' = 'run'
  ) => {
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
      // Fallback to client-side isomorphic compiler if server request fails
    }
    setReport(compileAndRunObstacle(codeToRun, fileToRun, mode === 'run'));
  };

  useEffect(() => {
    invokePythonBackendCompile(EXAMPLE_PROGRAMS[0].source, EXAMPLE_PROGRAMS[0].filename, 'run');
  }, []);

  const handleRunCompiler = (codeToRun = sourceCode, fileToRun = filename) => {
    setCliBannerOutput(null);
    setReport(compileAndRunObstacle(codeToRun, fileToRun, true));
    invokePythonBackendCompile(codeToRun, fileToRun, 'run');
    if (activeView !== 'workbench') {
      setActiveView('workbench');
    }
  };

  const handleRunCliCommand = async (cmd: 'check' | 'build' | 'fmt' | 'debug') => {
    try {
      const resp = await fetch('/api/obs/cli', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command: cmd, file: filename, source: sourceCode }),
      });
      if (resp.ok) {
        const data = await resp.json();
        const combined = [data.stdout, data.stderr].filter(Boolean).join('\n');
        setCliBannerOutput(`$ ${data.commandLine}\n${combined}`);
        if (cmd === 'fmt' && typeof data.formattedSource === 'string') {
          setSourceCode(data.formattedSource);
          invokePythonBackendCompile(data.formattedSource, filename, 'run');
        }
      }
    } catch {
      // ignore
    }
    if (cmd === 'check') {
      invokePythonBackendCompile(sourceCode, filename, 'check');
    } else if (cmd === 'build') {
      setInspectorTab('obir');
    }
  };

  const handleSelectExample = (exampleId: string) => {
    const found = EXAMPLE_PROGRAMS.find((e) => e.id === exampleId);
    if (!found) return;
    setSelectedExampleId(found.id);
    setFilename(found.filename);
    setSourceCode(found.source);
    setCliBannerOutput(null);
    setReport(compileAndRunObstacle(found.source, found.filename, true));
    invokePythonBackendCompile(found.source, found.filename, 'run');
    setActiveView('workbench');
  };

  const handleRerunTestSuite = () => {
    setTestResults(runAutomatedCompilerTestSuite());
  };

  const navItems: Array<{ id: PrimaryView; label: string }> = [
    { id: 'workbench', label: 'Compiler Workbench' },
    { id: 'tests', label: 'Automated Test Suite' },
    { id: 'spec', label: 'Language Spec & EBNF' },
    { id: 'milestones', label: 'Repository & Milestones' },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-[#0b0f17] text-slate-100">
      {/* Strict 3-Zone Top Bar Contract */}
      <header className="flex items-center justify-between gap-8 px-6 py-3.5 border-b border-slate-800 bg-slate-950/90 sticky top-0 z-30">
        {/* Zone 1: Single text element wordmark */}
        <a
          href="#workbench"
          onClick={(e) => {
            e.preventDefault();
            setActiveView('workbench');
          }}
          className="text-lg font-bold tracking-tight text-white font-display whitespace-nowrap shrink-0"
        >
          OBSTACLE
        </a>

        {/* Zone 2: 4 clean single-line text navigation links */}
        <nav
          aria-label="Primary navigation"
          className="flex items-center gap-6 text-sm font-medium text-slate-300 overflow-x-auto"
        >
          {navItems.map((item) => {
            const isCurrent = activeView === item.id;
            return (
              <a
                key={item.id}
                href={`#${item.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  setActiveView(item.id);
                }}
                className={`py-1 transition-colors whitespace-nowrap shrink-0 border-b-2 ${
                  isCurrent
                    ? 'text-amber-300 border-amber-400 font-semibold'
                    : 'text-slate-400 border-transparent hover:text-white'
                }`}
              >
                {item.label}
              </a>
            );
          })}
        </nav>

        {/* Zone 3: 1 primary action */}
        <div className="flex items-center shrink-0">
          <button
            onClick={() => handleRunCompiler()}
            className="px-4 py-2 text-xs font-semibold text-slate-950 bg-amber-400 hover:bg-amber-300 rounded-md transition-colors whitespace-nowrap shrink-0"
          >
            Run Program (obs run)
          </button>
        </div>
      </header>

      {/* Main Content Workspace */}
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-6 py-6">
        {activeView === 'workbench' && (
          <div className="space-y-6">
            {/* Context Bar & Preset Selector */}
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
              <div>
                <h1 className="text-2xl font-bold text-white tracking-tight">
                  OBSTACLE Compiler & OBIR Pipeline Workbench
                </h1>
                <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400 mt-1">
                  <span>Source Extension: .obs</span>
                  <span aria-hidden="true">·</span>
                  <span>
                    Execution Engine:{' '}
                    {typeof report.engine === 'string' && report.engine.includes('Native Rust')
                      ? report.engine
                      : report.engine === 'python-native'
                      ? 'Python 3.11 Reference OBIR VM'
                      : 'Isomorphic OBIR VM'}
                  </span>
                  <span aria-hidden="true">·</span>
                  <span>Zero-Python Native Foundation: Rust 1.75 + C++20 CMake (ABI v1.0.0)</span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <label
                  htmlFor="example-program-select"
                  className="text-xs font-medium text-slate-300 whitespace-nowrap"
                >
                  Load Verification Program:
                </label>
                <select
                  id="example-program-select"
                  value={selectedExampleId}
                  onChange={(e) => handleSelectExample(e.target.value)}
                  className="bg-slate-900 border border-slate-700 text-slate-100 text-xs rounded-md px-3 py-2 font-mono focus:outline-none focus:border-amber-400"
                >
                  {EXAMPLE_PROGRAMS.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      [{ex.category}] {ex.filename} — {ex.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Quick Example Switcher Buttons */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {EXAMPLE_PROGRAMS.map((ex) => {
                  const active = ex.id === selectedExampleId;
                  return (
                    <button
                      key={ex.id}
                      onClick={() => handleSelectExample(ex.id)}
                      className={`px-2.5 py-1.5 text-xs font-mono rounded-md transition-colors whitespace-nowrap shrink-0 ${
                        active
                          ? 'bg-slate-800 text-amber-300 border border-amber-400/50 font-semibold'
                          : 'bg-slate-900/80 text-slate-400 hover:text-slate-200 border border-slate-800'
                      }`}
                    >
                      {ex.filename}
                    </button>
                  );
                })}
              </div>

              <div className="text-xs text-slate-400">
                {currentExample.description}
              </div>
            </div>

            {cliBannerOutput && (
              <pre className="p-3.5 rounded-lg bg-slate-950 border border-amber-500/40 text-xs font-mono text-amber-200 overflow-x-auto whitespace-pre-wrap">
                {cliBannerOutput}
              </pre>
            )}

            {/* 2-Column Split: Source Code Editor (Left) & Compiler Pipeline Inspector (Right) */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch min-h-[560px]">
              {/* Left Column: .obs Source Editor */}
              <div className="lg:col-span-5 flex flex-col bg-slate-900/70 border border-slate-800 rounded-lg overflow-hidden">
                <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-800 bg-slate-950/60">
                  <div className="flex items-center gap-2 text-xs font-mono">
                    <span className="text-amber-300 font-semibold">{filename}</span>
                    <span className="text-slate-500" aria-hidden="true">
                      ·
                    </span>
                    <span className="text-slate-400 tabular-nums">{lineCount} lines</span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleRunCliCommand('fmt')}
                      className="px-2 py-1 text-xs font-mono text-slate-200 hover:text-white bg-slate-800 hover:bg-slate-700 rounded transition-colors whitespace-nowrap shrink-0"
                    >
                      obs fmt
                    </button>
                    <button
                      onClick={() => handleRunCliCommand('debug')}
                      className="px-2 py-1 text-xs font-mono text-slate-200 hover:text-white bg-slate-800 hover:bg-slate-700 rounded transition-colors whitespace-nowrap shrink-0"
                    >
                      obs debug
                    </button>
                    <button
                      onClick={() => handleRunCliCommand('check')}
                      className="px-2 py-1 text-xs font-mono text-slate-200 hover:text-white bg-slate-800 hover:bg-slate-700 rounded transition-colors whitespace-nowrap shrink-0"
                    >
                      obs check
                    </button>
                    <button
                      onClick={() => handleRunCliCommand('build')}
                      className="px-2 py-1 text-xs font-mono text-slate-200 hover:text-white bg-slate-800 hover:bg-slate-700 rounded transition-colors whitespace-nowrap shrink-0"
                    >
                      obs build
                    </button>
                    <button
                      onClick={() => handleRunCompiler()}
                      className="px-3 py-1 text-xs font-semibold text-slate-950 bg-amber-400 hover:bg-amber-300 rounded transition-colors whitespace-nowrap shrink-0"
                    >
                      obs run
                    </button>
                  </div>
                </div>

                {/* Editor with Gutter Line Numbers */}
                <div className="flex-1 flex bg-slate-950 font-mono text-xs overflow-hidden">
                  <div
                    aria-hidden="true"
                    className="py-4 px-3 text-right select-none text-slate-600 bg-slate-950 border-r border-slate-800/80 tabular-nums leading-6"
                  >
                    {Array.from({ length: lineCount }).map((_, idx) => (
                      <div key={idx + 1}>{idx + 1}</div>
                    ))}
                  </div>
                  <textarea
                    aria-label="OBSTACLE source code editor"
                    value={sourceCode}
                    onChange={(e) => {
                      const next = e.target.value;
                      setSourceCode(next);
                      setReport(compileAndRunObstacle(next, filename, true));
                    }}
                    spellCheck={false}
                    className="flex-1 p-4 bg-slate-950 text-slate-100 font-mono text-xs leading-6 focus:outline-none resize-none overflow-x-auto"
                  />
                </div>

                {/* Editor Footer Note */}
                <div className="px-4 py-2.5 border-t border-slate-800 bg-slate-950/60 flex items-center justify-between text-xs text-slate-400">
                  <span>Indentation: 4 spaces per block level</span>
                  <span className="font-mono tabular-nums truncate max-w-[260px]">
                    Expected: {currentExample.expectedOutput.replace(/\n/g, ', ')}
                  </span>
                </div>
              </div>

              {/* Right Column: Multi-Stage Compiler Pipeline Inspector */}
              <div className="lg:col-span-7 flex flex-col">
                <PipelineInspector
                  report={report}
                  activeTab={inspectorTab}
                  onSelectTab={setInspectorTab}
                />
              </div>
            </div>
          </div>
        )}

        {activeView === 'tests' && (
          <TestSuiteView
            results={testResults}
            onRerunTests={handleRerunTestSuite}
            onLoadExampleInWorkbench={(id) => handleSelectExample(id)}
          />
        )}

        {activeView === 'spec' && <LanguageSpecView />}

        {activeView === 'milestones' && <RepositoryMilestonesView />}
      </main>

      {/* Quiet Editorial Footer */}
      <footer className="border-t border-slate-800/80 py-4 px-6 text-xs text-slate-500 mt-auto">
        <div className="max-w-[1440px] mx-auto flex flex-wrap items-center justify-between gap-4">
          <div>
            OBSTACLE Programming Language (.obs) · Generation 1 Compiler & OBIR Virtual Machine
          </div>
          <div className="flex items-center gap-4">
            <button
              onClick={() => setActiveView('spec')}
              className="hover:text-slate-300 transition-colors whitespace-nowrap"
            >
              Formal EBNF Grammar
            </button>
            <span aria-hidden="true">·</span>
            <button
              onClick={() => setActiveView('tests')}
              className="hover:text-slate-300 transition-colors whitespace-nowrap"
            >
              End-to-End CLI Audit
            </button>
            <span aria-hidden="true">·</span>
            <button
              onClick={() => setActiveView('milestones')}
              className="hover:text-slate-300 transition-colors whitespace-nowrap"
            >
              Development Status
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
}
