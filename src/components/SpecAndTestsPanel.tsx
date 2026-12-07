import React, { useState } from 'react';
import { AutomatedTestCaseResult } from '../obstacle/types';
import { FORMAL_EBNF_GRAMMAR, MILESTONE_ROADMAP } from '../obstacle/specs';

interface TestSuiteViewProps {
  results: AutomatedTestCaseResult[];
  onRerunTests: () => void;
  onLoadExampleInWorkbench: (exampleId: string) => void;
}

export const TestSuiteView: React.FC<TestSuiteViewProps> = ({
  results,
  onRerunTests,
  onLoadExampleInWorkbench,
}) => {
  const [suiteFilter, setSuiteFilter] = useState<string>('ALL');

  const suites = [
    'ALL',
    'Lexer (Milestone 2)',
    'Parser & AST (Milestone 3)',
    'Static Type System (Milestone 5)',
    'Interpreter & Acceptance (Milestone 4)',
  ];

  const filtered =
    suiteFilter === 'ALL' ? results : results.filter((r) => r.suite === suiteFilter);

  const passedCount = results.filter((r) => r.passed).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h2 className="text-xl font-bold text-white">
            Automated Compiler & Lexer Test Suite
          </h2>
          <div className="flex items-center gap-2 text-xs text-slate-400 mt-1 font-mono tabular-nums">
            <span>
              {passedCount} of {results.length} assertions passing
            </span>
            <span aria-hidden="true">·</span>
            <span>Obstacle/tests/test_lexer.py & test_compiler.py</span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => onLoadExampleInWorkbench('factorial')}
            className="px-3.5 py-2 text-xs font-medium text-slate-200 bg-slate-800 hover:bg-slate-700 rounded-md transition-colors whitespace-nowrap shrink-0"
          >
            Open factorial.obs in Editor
          </button>
          <button
            onClick={onRerunTests}
            className="px-4 py-2 text-xs font-semibold text-slate-950 bg-amber-400 hover:bg-amber-300 rounded-md transition-colors whitespace-nowrap shrink-0"
          >
            Re-run Automated Tests
          </button>
        </div>
      </div>

      {/* Interactive Suite Filter Bar */}
      <div className="flex flex-wrap items-center gap-1.5">
        {suites.map((s) => (
          <button
            key={s}
            onClick={() => setSuiteFilter(s)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
              suiteFilter === s
                ? 'bg-amber-500 text-slate-950 font-semibold'
                : 'bg-slate-900 text-slate-300 hover:text-white border border-slate-800'
            }`}
          >
            {s === 'ALL' ? `All Test Suites (${results.length})` : s}
          </button>
        ))}
      </div>

      {/* Test Results Table */}
      <div className="border border-slate-800 rounded-lg overflow-hidden bg-slate-900/60">
        <table className="w-full text-left border-collapse text-xs">
          <thead>
            <tr className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
              <th className="py-3 px-4 font-medium">Result</th>
              <th className="py-3 px-4 font-medium">Subsystem Suite</th>
              <th className="py-3 px-4 font-medium">Test Case Identifier</th>
              <th className="py-3 px-4 font-medium">Formal Specification Assertion</th>
              <th className="py-3 px-4 font-medium">Actual Output / Verification</th>
              <th className="py-3 px-4 font-medium text-right">Time</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {filtered.map((tc) => (
              <tr key={tc.id} className="hover:bg-slate-800/40">
                <td className="py-3 px-4 font-mono font-semibold whitespace-nowrap">
                  {tc.passed ? (
                    <span className="text-emerald-400">PASS</span>
                  ) : (
                    <span className="text-red-400">FAIL</span>
                  )}
                </td>
                <td className="py-3 px-4 text-slate-300 whitespace-nowrap">{tc.suite}</td>
                <td className="py-3 px-4 font-mono text-amber-300 whitespace-nowrap">
                  {tc.name}
                </td>
                <td className="py-3 px-4 text-slate-300">{tc.assertionSummary}</td>
                <td className="py-3 px-4 font-mono text-slate-200">{tc.actualOutput}</td>
                <td className="py-3 px-4 text-right font-mono text-slate-400 tabular-nums whitespace-nowrap">
                  {tc.durationMs} ms
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const LanguageSpecView: React.FC = () => {
  const [section, setSection] = useState<'grammar' | 'lexical' | 'types'>('grammar');

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h2 className="text-xl font-bold text-white">
            OBSTACLE Formal Language Specification & EBNF Grammar
          </h2>
          <div className="flex items-center gap-2 text-xs text-slate-400 mt-1">
            <span>Specification v0.1.0</span>
            <span aria-hidden="true">·</span>
            <span>Source Extension: .obs</span>
            <span aria-hidden="true">·</span>
            <span>Intermediate Representation: OBIR</span>
          </div>
        </div>

        <div className="flex items-center gap-1 p-1 bg-slate-900 border border-slate-800 rounded-lg">
          <button
            onClick={() => setSection('grammar')}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
              section === 'grammar'
                ? 'bg-amber-500 text-slate-950 font-semibold'
                : 'text-slate-300 hover:text-white'
            }`}
          >
            Formal EBNF Grammar
          </button>
          <button
            onClick={() => setSection('lexical')}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
              section === 'lexical'
                ? 'bg-amber-500 text-slate-950 font-semibold'
                : 'text-slate-300 hover:text-white'
            }`}
          >
            Lexical Rules & Tokens
          </button>
          <button
            onClick={() => setSection('types')}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
              section === 'types'
                ? 'bg-amber-500 text-slate-950 font-semibold'
                : 'text-slate-300 hover:text-white'
            }`}
          >
            Static Type System
          </button>
        </div>
      </div>

      {section === 'grammar' && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200">
              Obstacle/docs/grammar.ebnf
            </h3>
            <span className="text-xs font-mono text-slate-400">
              ISO/IEC 14977 Extended Backus-Naur Form
            </span>
          </div>
          <pre className="p-5 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono text-slate-200 overflow-x-auto leading-relaxed">
            {FORMAL_EBNF_GRAMMAR}
          </pre>
        </div>
      )}

      {section === 'lexical' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="p-5 rounded-lg bg-slate-900/70 border border-slate-800 space-y-3">
            <h3 className="text-base font-semibold text-white">
              Indentation Stack & Block Boundary Rules
            </h3>
            <p className="text-sm text-slate-300 leading-relaxed">
              OBSTACLE uses an explicit lexical indentation stack initialized to column{' '}
              <code className="text-amber-300">[0]</code>. Block headers end with{' '}
              <code className="text-amber-300">:</code> followed by a newline.
            </p>
            <ul className="space-y-2 text-xs text-slate-300 list-disc pl-5">
              <li>
                When a logical line’s leading space count exceeds the top of the indentation stack,
                the lexer pushes the new column depth and emits an{' '}
                <code className="text-amber-300">INDENT</code> token.
              </li>
              <li>
                When the leading space count decreases, the lexer pops levels and emits one{' '}
                <code className="text-amber-300">DEDENT</code> token per closed block. If the target
                column does not match an existing level on the stack, a{' '}
                <code className="text-red-300">LexError</code> is raised.
              </li>
              <li>
                Inside open parentheses <code className="text-amber-300">()</code>, list brackets{' '}
                <code className="text-amber-300">[]</code>, or braces{' '}
                <code className="text-amber-300">{'{}'}</code>, logical line breaks and indentation
                tokens are suppressed.
              </li>
            </ul>
          </div>

          <div className="p-5 rounded-lg bg-slate-900/70 border border-slate-800 space-y-3">
            <h3 className="text-base font-semibold text-white">
              Token Categories & Operators
            </h3>
            <div className="space-y-2 text-xs">
              <div className="py-2 border-b border-slate-800">
                <div className="font-semibold text-slate-200">Declaration & Control Keywords</div>
                <div className="font-mono text-amber-300 mt-1">
                  module, import, fn, let, mut, type, struct, enum, trait, if, elif, else, for, in,
                  while, return, break, continue, match
                </div>
              </div>
              <div className="py-2 border-b border-slate-800">
                <div className="font-semibold text-slate-200">AI-Native & Async Keywords</div>
                <div className="font-mono text-amber-300 mt-1">
                  tensor, grad, async, await, Tensor
                </div>
              </div>
              <div className="py-2">
                <div className="font-semibold text-slate-200">Operators & Arrows</div>
                <div className="font-mono text-emerald-300 mt-1">
                  + - * / % ** @ (matmul) == != &lt; &lt;= &gt; &gt;= = += -= *= /= -&gt; :
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {section === 'types' && (
        <div className="border border-slate-800 rounded-lg overflow-hidden bg-slate-900/60">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
                <th className="py-3 px-4 font-medium">Type Identifier</th>
                <th className="py-3 px-4 font-medium">Classification</th>
                <th className="py-3 px-4 font-medium">Static Verification Rule</th>
                <th className="py-3 px-4 font-medium">Example Syntax</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              <tr>
                <td className="py-3 px-4 font-mono text-amber-300 font-semibold">
                  Int, Int8..Int64
                </td>
                <td className="py-3 px-4 text-slate-300">Signed Integer Primitives</td>
                <td className="py-3 px-4 text-slate-300">
                  Exact integer arithmetic; widens safely to Float64 when annotated
                </td>
                <td className="py-3 px-4 font-mono text-slate-200">let count: Int = 1_000</td>
              </tr>
              <tr>
                <td className="py-3 px-4 font-mono text-amber-300 font-semibold">
                  Float64, Float32, Float16
                </td>
                <td className="py-3 px-4 text-slate-300">IEEE-754 Floating-Point</td>
                <td className="py-3 px-4 text-slate-300">
                  Supports decimal and scientific notation literals (2.5e-3)
                </td>
                <td className="py-3 px-4 font-mono text-slate-200">let lr: Float64 = 0.001</td>
              </tr>
              <tr>
                <td className="py-3 px-4 font-mono text-amber-300 font-semibold">String, Bool, Void</td>
                <td className="py-3 px-4 text-slate-300">Core Scalar Types</td>
                <td className="py-3 px-4 text-slate-300">
                  No implicit String+Int coercion; requires explicit str(x)
                </td>
                <td className="py-3 px-4 font-mono text-slate-200">
                  let name: String = "OBSTACLE"
                </td>
              </tr>
              <tr>
                <td className="py-3 px-4 font-mono text-amber-300 font-semibold">List[T]</td>
                <td className="py-3 px-4 text-slate-300">Homogeneous Parametric Collection</td>
                <td className="py-3 px-4 text-slate-300">
                  All elements in a list literal must unify with element type T
                </td>
                <td className="py-3 px-4 font-mono text-slate-200">
                  let items: List[Int] = [1, 2, 3]
                </td>
              </tr>
              <tr>
                <td className="py-3 px-4 font-mono text-amber-300 font-semibold">Tensor</td>
                <td className="py-3 px-4 text-slate-300">OBSTACLE Intelligence Primitive</td>
                <td className="py-3 px-4 text-slate-300">
                  Supports elementwise (+, -, *, /) and contraction (@) operators
                </td>
                <td className="py-3 px-4 font-mono text-slate-200">
                  let w: Tensor = tensor([1.0, 2.0])
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export const RepositoryMilestonesView: React.FC = () => {
  return (
    <div className="space-y-6">
      <div className="pb-4 border-b border-slate-800">
        <h2 className="text-xl font-bold text-white">
          OBSTACLE Repository Architecture & Milestone Roadmap
        </h2>
        <div className="flex items-center gap-2 text-xs text-slate-400 mt-1">
          <span>Generation 1 Implementation (Python 3.11 + Isomorphic TypeScript Workbench)</span>
          <span aria-hidden="true">·</span>
          <span>Zero Empty Placeholder Modules</span>
        </div>
      </div>

      <div className="border border-slate-800 rounded-lg overflow-hidden bg-slate-900/60">
        <table className="w-full text-left border-collapse text-xs">
          <thead>
            <tr className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
              <th className="py-3 px-4 font-medium">Milestone</th>
              <th className="py-3 px-4 font-medium">Engineering Subsystem</th>
              <th className="py-3 px-4 font-medium">Status</th>
              <th className="py-3 px-4 font-medium">Implemented Source Modules</th>
              <th className="py-3 px-4 font-medium">Architectural Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {MILESTONE_ROADMAP.map((m) => (
              <tr key={m.number} className="hover:bg-slate-800/40">
                <td className="py-3 px-4 font-mono text-slate-400 tabular-nums whitespace-nowrap">
                  Milestone {String(m.number).padStart(2, '0')}
                </td>
                <td className="py-3 px-4 font-semibold text-slate-100 whitespace-nowrap">
                  {m.title}
                </td>
                <td className="py-3 px-4 font-mono whitespace-nowrap">
                  {m.status === 'Completed' && (
                    <span className="text-emerald-400 font-semibold">Completed</span>
                  )}
                  {m.status === 'In Progress' && (
                    <span className="text-amber-300 font-semibold">In Progress</span>
                  )}
                  {m.status === 'Planned' && <span className="text-slate-500">Planned</span>}
                </td>
                <td className="py-3 px-4 font-mono text-slate-300">{m.modulePath}</td>
                <td className="py-3 px-4 text-slate-300">{m.summary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
