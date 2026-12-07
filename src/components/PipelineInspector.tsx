import React, { useState } from 'react';
import { ASTNodeDict, CompilationReport, TokenType } from '../obstacle/types';

export type InspectorTab = 'execution' | 'tokens' | 'ast' | 'symbols' | 'obir';

interface PipelineInspectorProps {
  report: CompilationReport;
  activeTab: InspectorTab;
  onSelectTab: (tab: InspectorTab) => void;
}

function ASTTreeView({ node, depth = 0 }: { node: ASTNodeDict; depth?: number }) {
  const entries = Object.entries(node).filter(
    ([key]) => key !== 'kind' && key !== 'line' && key !== 'column'
  );

  return (
    <div className={depth > 0 ? 'ml-5 pl-3 border-l border-slate-800/90 mt-1.5' : ''}>
      <div className="flex items-baseline gap-2 text-xs font-mono">
        <span className="font-semibold text-amber-300">{node.kind}</span>
        <span className="text-slate-500 tabular-nums">
          line {node.line}:{node.column}
        </span>
      </div>

      <div className="mt-1 space-y-1">
        {entries.map(([key, value]) => {
          if (value === null || value === undefined) return null;

          if (Array.isArray(value)) {
            if (value.length === 0) return null;
            return (
              <div key={key} className="text-xs">
                <span className="font-mono text-slate-400">{key}:</span>
                <div className="mt-0.5 space-y-1">
                  {value.map((child, idx) => {
                    if (child && typeof child === 'object' && 'kind' in child) {
                      return (
                        <ASTTreeView
                          key={`${key}-${idx}`}
                          node={child as ASTNodeDict}
                          depth={depth + 1}
                        />
                      );
                    }
                    if (child && typeof child === 'object' && 'value' in child) {
                      const callArg = child as { name: string | null; value: ASTNodeDict };
                      return (
                        <div key={`${key}-${idx}`} className="ml-4">
                          {callArg.name && (
                            <span className="font-mono text-slate-400 mr-1">{callArg.name}:</span>
                          )}
                          <ASTTreeView node={callArg.value} depth={depth + 1} />
                        </div>
                      );
                    }
                    return (
                      <div key={`${key}-${idx}`} className="ml-4 font-mono text-slate-300">
                        {JSON.stringify(child)}
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          }

          if (typeof value === 'object' && 'kind' in (value as Record<string, unknown>)) {
            return (
              <div key={key} className="text-xs">
                <span className="font-mono text-slate-400">{key}:</span>
                <ASTTreeView node={value as ASTNodeDict} depth={depth + 1} />
              </div>
            );
          }

          return (
            <div key={key} className="flex items-baseline gap-2 text-xs font-mono ml-2">
              <span className="text-slate-400">{key}:</span>
              <span className="text-emerald-300">{JSON.stringify(value)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export const PipelineInspector: React.FC<PipelineInspectorProps> = ({
  report,
  activeTab,
  onSelectTab,
}) => {
  const [tokenFilter, setTokenFilter] = useState<'all' | 'non-structural'>('all');

  const filteredTokens = report.tokens.filter((t) => {
    if (tokenFilter === 'non-structural') {
      return (
        t.type !== TokenType.NEWLINE &&
        t.type !== TokenType.INDENT &&
        t.type !== TokenType.DEDENT &&
        t.type !== TokenType.EOF
      );
    }
    return true;
  });

  const nonBuiltinSymbols = report.symbols.filter((s) => s.kind !== 'builtin');

  const tabs: Array<{ id: InspectorTab; label: string; count?: number }> = [
    { id: 'execution', label: 'Execution & Diagnostics' },
    { id: 'tokens', label: 'Lexer Tokens', count: report.tokens.length },
    {
      id: 'ast',
      label: 'Parser AST',
      count: ((report.ast?.statements as unknown[]) || []).length,
    },
    { id: 'symbols', label: 'Type & Symbol Table', count: nonBuiltinSymbols.length },
    {
      id: 'obir',
      label: 'OBIR Instructions',
      count: report.obir?.instructions.length || 0,
    },
  ];

  return (
    <div className="flex flex-col h-full bg-slate-900/70 border border-slate-800 rounded-lg overflow-hidden">
      {/* Interactive Stage Selector Bar */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-800 bg-slate-950/60 overflow-x-auto">
        <div className="flex items-center gap-1" role="tablist" aria-label="Compiler pipeline stages">
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={isActive}
                onClick={() => onSelectTab(tab.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  isActive
                    ? 'bg-amber-500 text-slate-950 font-semibold'
                    : 'text-slate-300 hover:text-white hover:bg-slate-800/70'
                }`}
              >
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span
                    className={`ml-1.5 font-mono tabular-nums ${
                      isActive ? 'text-slate-900' : 'text-slate-400'
                    }`}
                  >
                    ({tab.count})
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="hidden 2xl:flex items-center text-xs text-slate-400 font-mono tabular-nums whitespace-nowrap shrink-0 ml-2">
          <span>{report.durationMs} ms</span>
        </div>
      </div>

      {/* Stage Content Viewport */}
      <div className="flex-1 overflow-y-auto p-5">
        {activeTab === 'execution' && (
          <div className="space-y-6">
            {/* Compiler Diagnostics Section */}
            {report.diagnostics.length > 0 ? (
              <div className="border border-red-500/40 bg-red-950/20 rounded-lg p-4">
                <div className="flex items-center justify-between mb-2">
                  <h3 className="text-sm font-semibold text-red-300">
                    Compiler Diagnostic Report ({report.diagnostics.length} error)
                  </h3>
                  <span className="text-xs font-mono text-red-400 tabular-nums">
                    Stage: {report.diagnostics[0].stage}Error · Line {report.diagnostics[0].line}, Col{' '}
                    {report.diagnostics[0].column}
                  </span>
                </div>
                {report.diagnostics.map((d, idx) => (
                  <pre
                    key={idx}
                    className="text-xs font-mono text-red-200 bg-slate-950/80 border border-red-900/50 rounded p-3 overflow-x-auto whitespace-pre"
                  >
                    {d.formatted}
                  </pre>
                ))}
              </div>
            ) : (
              <div className="border border-slate-800 bg-slate-950/60 rounded-lg p-4">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-slate-200">
                    Standard Output (obs run {report.filename})
                  </h3>
                  <div className="flex items-center gap-2 text-xs text-slate-400 font-mono tabular-nums">
                    <span>Status: Verified</span>
                    <span aria-hidden="true">·</span>
                    <span>{report.execution?.step_count ?? 0} runtime steps</span>
                  </div>
                </div>
                <pre
                  data-testid="execution-stdout"
                  className="text-sm font-mono text-emerald-300 bg-slate-950 border border-slate-800/90 rounded p-4 min-h-[110px] overflow-x-auto whitespace-pre-wrap"
                >
                  {report.execution && report.execution.stdout.length > 0
                    ? report.execution.output_text
                    : '(Program completed with no stdout output)'}
                </pre>
              </div>
            )}

            {/* Global Environment Bindings Snapshot */}
            {report.execution && Object.keys(report.execution.globals).length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-slate-200 mb-2.5">
                  Runtime Global Environment Bindings
                </h3>
                <div className="border border-slate-800 rounded-lg overflow-hidden">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
                        <th className="py-2.5 px-4 font-medium">Binding Identifier</th>
                        <th className="py-2.5 px-4 font-medium">Evaluated Value</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70 font-mono">
                      {Object.entries(report.execution.globals).map(([name, val]) => (
                        <tr key={name} className="hover:bg-slate-800/40">
                          <td className="py-2 px-4 text-amber-300 font-medium">{name}</td>
                          <td className="py-2 px-4 text-slate-200 tabular-nums">{val}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Pipeline Stage Summary */}
            <div className="border-t border-slate-800 pt-4">
              <h3 className="text-xs font-medium text-slate-400 mb-3">
                Compiler Pipeline Stage Summary
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-slate-400">1. Lexical Analysis</div>
                  <div className="mt-1 text-base font-semibold font-mono tabular-nums text-slate-100">
                    {report.tokens.length} tokens
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-slate-400">2. Syntax Parser</div>
                  <div className="mt-1 text-base font-semibold font-mono tabular-nums text-slate-100">
                    {((report.ast?.statements as unknown[]) || []).length} top-level nodes
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-slate-400">3. Static Type Checker</div>
                  <div className="mt-1 text-base font-semibold font-mono tabular-nums text-slate-100">
                    {nonBuiltinSymbols.length} checked symbols
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-slate-400">4. OBIR Generator</div>
                  <div className="mt-1 text-base font-semibold font-mono tabular-nums text-slate-100">
                    {report.obir?.instructions.length || 0} instructions
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'tokens' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-200">
                  Lexical Token Stream (Milestone 2 Lexer)
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Source-tracked tokens including indentation block boundaries (INDENT / DEDENT).
                </p>
              </div>
              <div className="flex items-center gap-1 p-1 bg-slate-950 border border-slate-800 rounded-md">
                <button
                  onClick={() => setTokenFilter('all')}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                    tokenFilter === 'all'
                      ? 'bg-slate-800 text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  All Tokens ({report.tokens.length})
                </button>
                <button
                  onClick={() => setTokenFilter('non-structural')}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                    tokenFilter === 'non-structural'
                      ? 'bg-slate-800 text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Exclude Layout Tokens
                </button>
              </div>
            </div>

            <div className="border border-slate-800 rounded-lg overflow-hidden">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
                    <th className="py-2.5 px-3 font-medium text-right">#</th>
                    <th className="py-2.5 px-3 font-medium">TokenType</th>
                    <th className="py-2.5 px-3 font-medium">Lexeme</th>
                    <th className="py-2.5 px-3 font-medium">Literal Value</th>
                    <th className="py-2.5 px-3 font-medium text-right">Line:Col</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  {filteredTokens.map((tok, index) => (
                    <tr key={`${tok.line}-${tok.column}-${index}`} className="hover:bg-slate-800/40">
                      <td className="py-2 px-3 text-right text-slate-500 tabular-nums">
                        {index + 1}
                      </td>
                      <td className="py-2 px-3 text-amber-300 font-medium">{tok.type}</td>
                      <td className="py-2 px-3 text-slate-200">{tok.lexeme || 'EOF'}</td>
                      <td className="py-2 px-3 text-emerald-300 tabular-nums">
                        {tok.literal !== null && tok.literal !== undefined
                          ? JSON.stringify(tok.literal)
                          : '—'}
                      </td>
                      <td className="py-2 px-3 text-right text-slate-400 tabular-nums">
                        {tok.line}:{tok.column}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {activeTab === 'ast' && (
          <div className="space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">
                Abstract Syntax Tree (Milestone 3 Recursive-Descent Parser)
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Hierarchical syntax representation parsed according to Obstacle/docs/grammar.ebnf.
              </p>
            </div>

            {report.ast ? (
              <div className="p-4 rounded-lg bg-slate-950 border border-slate-800 overflow-x-auto">
                <ASTTreeView node={report.ast} />
              </div>
            ) : (
              <div className="p-6 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-400">
                AST could not be constructed due to a lexical or syntax error. Fix the diagnostic to view the syntax tree.
              </div>
            )}
          </div>
        )}

        {activeTab === 'symbols' && (
          <div className="space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">
                Lexical Symbol Table & Static Type Checker (Milestone 5)
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Verified bindings, mutability flags (let vs mut), and static types across lexical scopes.
              </p>
            </div>

            {nonBuiltinSymbols.length > 0 ? (
              <div className="border border-slate-800 rounded-lg overflow-hidden">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
                      <th className="py-2.5 px-3 font-medium">Identifier</th>
                      <th className="py-2.5 px-3 font-medium">Category</th>
                      <th className="py-2.5 px-3 font-medium">Static Type</th>
                      <th className="py-2.5 px-3 font-medium">Mutability</th>
                      <th className="py-2.5 px-3 font-medium">Lexical Scope</th>
                      <th className="py-2.5 px-3 font-medium text-right">Declaration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono">
                    {nonBuiltinSymbols.map((sym, idx) => (
                      <tr key={`${sym.scope}-${sym.name}-${idx}`} className="hover:bg-slate-800/40">
                        <td className="py-2 px-3 text-slate-100 font-semibold">{sym.name}</td>
                        <td className="py-2 px-3 text-slate-300">{sym.kind}</td>
                        <td className="py-2 px-3 text-amber-300">
                          {sym.kind === 'function'
                            ? `(${sym.param_types.join(', ')}) -> ${sym.type}`
                            : sym.type}
                        </td>
                        <td className="py-2 px-3 text-slate-300">
                          {sym.kind === 'variable' ? (sym.mutable ? 'mut (mutable)' : 'let (immutable)') : '—'}
                        </td>
                        <td className="py-2 px-3 text-slate-400">{sym.scope}</td>
                        <td className="py-2 px-3 text-right text-slate-400 tabular-nums">
                          {sym.line}:{sym.column}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="p-6 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-400">
                No user symbols recorded (or semantic verification halted on an earlier error).
              </div>
            )}
          </div>
        )}

        {activeTab === 'obir' && (
          <div className="space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">
                OBIR — OBSTACLE Intermediate Representation (Milestone 7)
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Typed 3-address SSA-style instruction stream lowered from the validated AST.
              </p>
            </div>

            {report.obir ? (
              <pre className="p-4 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono text-slate-200 overflow-x-auto leading-relaxed">
                {report.obir.text}
              </pre>
            ) : (
              <div className="p-6 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-400">
                OBIR emission skipped because an earlier compilation stage reported a diagnostic.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
