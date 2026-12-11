import React, { useState } from 'react';
import {
  Play,
  AlertCircle,
  CheckCircle2,
  Terminal,
  ChevronDown,
  ChevronUp,
  X,
  Trash2,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import { ASTNodeDict, CompilationReport, TokenType } from '../obstacle/types';

export type BottomPanelTab =
  | 'output'
  | 'problems'
  | 'tokens'
  | 'ast'
  | 'symbols'
  | 'obir'
  | 'terminal';

interface BottomPanelProps {
  report: CompilationReport;
  activeTab: BottomPanelTab;
  onSelectTab: (tab: BottomPanelTab) => void;
  cliOutput: string | null;
  onClearCliOutput: () => void;
  onRunProgram: () => void;
  onRunCliCommand: (cmd: 'check' | 'build' | 'fmt' | 'debug') => void;
  onJumpToLine: (line: number) => void;
  height: number;
  isMaximized: boolean;
  onToggleMaximize: () => void;
  onClose: () => void;
  onStartResize: (e: React.MouseEvent) => void;
}

function ASTNodeItem({ node, depth = 0 }: { node: ASTNodeDict; depth?: number }) {
  const [collapsed, setCollapsed] = useState(depth > 2);
  const entries = Object.entries(node).filter(
    ([key]) => key !== 'kind' && key !== 'line' && key !== 'column'
  );

  return (
    <div className={depth > 0 ? 'ml-4 pl-3 border-l border-slate-200 dark:border-[#333333] mt-1' : ''}>
      <button
        type="button"
        onClick={() => setCollapsed((c) => !c)}
        className="flex items-center gap-1.5 text-xs font-mono text-left hover:text-slate-900 dark:hover:text-white"
      >
        <span className="text-slate-400 dark:text-[#858585] w-3">
          {entries.length > 0 ? (collapsed ? '▸' : '▾') : '·'}
        </span>
        <span className="font-semibold text-[#0078d4] dark:text-[#4fc1ff]">{node.kind}</span>
        <span className="text-slate-400 dark:text-[#6e7681] tabular-nums">
          line {node.line}:{node.column}
        </span>
      </button>

      {!collapsed && entries.length > 0 && (
        <div className="mt-1 space-y-1">
          {entries.map(([key, value]) => {
            if (value === null || value === undefined) return null;

            if (Array.isArray(value)) {
              if (value.length === 0) return null;
              return (
                <div key={key} className="text-xs ml-4">
                  <span className="font-mono text-slate-500 dark:text-[#9da5b4]">{key}:</span>
                  <div className="mt-0.5 space-y-1">
                    {value.map((child, idx) => {
                      if (child && typeof child === 'object' && 'kind' in child) {
                        return (
                          <ASTNodeItem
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
                              <span className="font-mono text-slate-500 dark:text-[#9da5b4] mr-1">
                                {callArg.name}:
                              </span>
                            )}
                            <ASTNodeItem node={callArg.value} depth={depth + 1} />
                          </div>
                        );
                      }
                      return (
                        <div
                          key={`${key}-${idx}`}
                          className="ml-4 font-mono text-slate-700 dark:text-[#cccccc]"
                        >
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
                <div key={key} className="text-xs ml-4">
                  <span className="font-mono text-slate-500 dark:text-[#9da5b4]">{key}:</span>
                  <ASTNodeItem node={value as ASTNodeDict} depth={depth + 1} />
                </div>
              );
            }

            return (
              <div key={key} className="flex items-baseline gap-2 text-xs font-mono ml-4">
                <span className="text-slate-500 dark:text-[#9da5b4]">{key}:</span>
                <span className="text-emerald-700 dark:text-emerald-400">
                  {JSON.stringify(value)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export const BottomPanel: React.FC<BottomPanelProps> = ({
  report,
  activeTab,
  onSelectTab,
  cliOutput,
  onClearCliOutput,
  onRunProgram,
  onRunCliCommand,
  onJumpToLine,
  height,
  isMaximized,
  onToggleMaximize,
  onClose,
  onStartResize,
}) => {
  const [tokenFilter, setTokenFilter] = useState<'all' | 'code'>('all');
  const [showAdvancedRuntime, setShowAdvancedRuntime] = useState(true);

  const nonBuiltinSymbols = report.symbols.filter((s) => s.kind !== 'builtin');
  const filteredTokens = report.tokens.filter((t) => {
    if (tokenFilter === 'code') {
      return (
        t.type !== TokenType.NEWLINE &&
        t.type !== TokenType.INDENT &&
        t.type !== TokenType.DEDENT &&
        t.type !== TokenType.EOF
      );
    }
    return true;
  });

  const tabs: Array<{ id: BottomPanelTab; label: string; count?: number; isError?: boolean }> = [
    { id: 'output', label: 'Output' },
    {
      id: 'problems',
      label: 'Problems',
      count: report.diagnostics.length,
      isError: report.diagnostics.length > 0,
    },
    { id: 'terminal', label: 'CLI Tools' },
    { id: 'symbols', label: 'Symbols', count: nonBuiltinSymbols.length },
    { id: 'tokens', label: 'Tokens', count: report.tokens.length },
    { id: 'ast', label: 'Syntax Tree' },
    { id: 'obir', label: 'OBIR', count: report.obir?.instructions.length || 0 },
  ];

  return (
    <section
      aria-label="Output and Compiler Panel"
      style={{ height: isMaximized ? '65vh' : `${height}px` }}
      className="shrink-0 flex flex-col bg-[#f8f8f8] dark:bg-[#181818] border-t border-slate-200 dark:border-[#2b2b2b]"
    >
      {/* Top Resize Drag Handle */}
      <div
        role="separator"
        aria-orientation="horizontal"
        aria-label="Resize output panel"
        onMouseDown={onStartResize}
        className="h-1 cursor-row-resize hover:bg-[#0078d4]/60 transition-colors shrink-0"
      />

      {/* VS Code Panel Header Tabs */}
      <div className="flex items-center justify-between gap-4 px-3 border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f3f3f3] dark:bg-[#181818] shrink-0">
        <div
          role="tablist"
          aria-label="Bottom panel views"
          className="flex items-center gap-4 overflow-x-auto"
        >
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                type="button"
                aria-selected={isActive}
                onClick={() => onSelectTab(tab.id)}
                className={`py-2 text-xs font-medium border-b-2 transition-colors whitespace-nowrap shrink-0 flex items-center gap-1.5 ${
                  isActive
                    ? 'border-[#0078d4] text-slate-900 dark:text-white'
                    : 'border-transparent text-slate-500 dark:text-[#969696] hover:text-slate-900 dark:hover:text-[#e5e5e5]'
                }`}
              >
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span
                    className={`font-mono text-[11px] tabular-nums ${
                      tab.isError
                        ? 'text-red-600 dark:text-red-400 font-semibold'
                        : 'text-slate-400 dark:text-[#6e7681]'
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <span className="hidden sm:inline text-[11px] font-mono tabular-nums text-slate-500 dark:text-[#858585] mr-2">
            {report.durationMs} ms
          </span>
          <button
            type="button"
            onClick={onRunProgram}
            title="Run program (Ctrl+Enter)"
            className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
          >
            <Play className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={onToggleMaximize}
            title={isMaximized ? 'Restore panel height' : 'Maximize panel'}
            className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
          >
            {isMaximized ? (
              <Minimize2 className="w-3.5 h-3.5" />
            ) : (
              <Maximize2 className="w-3.5 h-3.5" />
            )}
          </button>
          <button
            type="button"
            onClick={onClose}
            title="Hide panel"
            className="p-1.5 rounded text-slate-600 dark:text-[#cccccc] hover:bg-slate-200 dark:hover:bg-[#2a2d2e] transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Panel Body */}
      <div className="flex-1 overflow-y-auto p-4 text-xs bg-white dark:bg-[#1e1e1e]">
        {activeTab === 'output' && (
          <div className="space-y-4">
            {report.diagnostics.length > 0 ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-red-600 dark:text-red-400 font-medium">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>
                      Program stopped with {report.diagnostics.length}{' '}
                      {report.diagnostics.length === 1 ? 'error' : 'errors'}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => onJumpToLine(report.diagnostics[0].line)}
                    className="text-xs text-[#0078d4] dark:text-[#4fc1ff] hover:underline whitespace-nowrap shrink-0"
                  >
                    Go to line {report.diagnostics[0].line}
                  </button>
                </div>
                {report.diagnostics.map((d, idx) => (
                  <pre
                    key={idx}
                    className="p-3 rounded bg-red-50 dark:bg-red-950/25 border border-red-200 dark:border-red-900/50 text-red-800 dark:text-red-200 font-mono overflow-x-auto whitespace-pre"
                  >
                    {d.formatted}
                  </pre>
                ))}
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-slate-500 dark:text-[#969696]">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                    <span className="font-medium text-slate-800 dark:text-[#e5e5e5]">
                      Program Output
                    </span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono">{report.filename}</span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono tabular-nums">
                      {report.execution?.step_count ?? 0} steps
                    </span>
                  </div>
                  <span className="font-mono text-[11px]">
                    {typeof report.engine === 'string' && report.engine.includes('Native Rust')
                      ? report.engine
                      : report.engine === 'python-native'
                      ? 'Python Reference VM'
                      : 'Built-in OBIR VM'}
                  </span>
                </div>

                <pre
                  data-testid="execution-stdout"
                  className="p-3.5 rounded bg-[#f8f8f8] dark:bg-[#141414] border border-slate-200 dark:border-[#2b2b2b] font-mono text-[13px] leading-relaxed text-emerald-800 dark:text-emerald-300 overflow-x-auto whitespace-pre-wrap min-h-[72px]"
                >
                  {report.execution && report.execution.stdout.length > 0
                    ? report.execution.output_text
                    : '(Program finished with no printed output)'}
                </pre>
              </div>
            )}

            {/* AGI & Game World Simulation Snapshot (when present) */}
            {report.execution?.engine_state && (() => {
              const rawState = report.execution.engine_state as unknown as Record<string, unknown>;
              const worldsList = (
                Array.isArray(rawState.worlds)
                  ? rawState.worlds
                  : Object.values((rawState.worlds as Record<string, unknown>) || {})
              ) as Array<Record<string, unknown>>;
              const agentsList = (
                Array.isArray(rawState.agents)
                  ? rawState.agents
                  : Object.values((rawState.agents as Record<string, unknown>) || {})
              ) as Array<Record<string, unknown>>;
              const npcsList = (
                Array.isArray(rawState.npcs)
                  ? rawState.npcs
                  : Object.values((rawState.npcs as Record<string, unknown>) || {})
              ) as Array<Record<string, unknown>>;

              const firstWorld = worldsList[0] || {};
              const simTicks = Number(rawState.simulation_ticks ?? firstWorld.tick_count ?? 0);
              const simTimeSec = Number(rawState.simulation_time_sec ?? firstWorld.sim_time ?? 0);
              const checksumDisplay = String(
                rawState.deterministic_checksum ?? firstWorld.checksum ?? '0x00000000'
              );

              const rawEntities = Array.isArray(rawState.ecs_entities)
                ? (rawState.ecs_entities as Array<Record<string, unknown>>)
                : Array.isArray(firstWorld.entities)
                ? (firstWorld.entities as Array<Record<string, unknown>>)
                : [];

              const entitiesList = rawEntities.map((ent, idx) => {
                const pos = Array.isArray(ent.position)
                  ? (ent.position as number[])
                  : [Number(ent.x ?? 0), Number(ent.y ?? 0), Number(ent.z ?? 0)];
                const vel = Array.isArray(ent.velocity)
                  ? (ent.velocity as number[])
                  : [Number(ent.vx ?? 0), Number(ent.vy ?? 0), Number(ent.vz ?? 0)];
                return {
                  id: Number(ent.id ?? idx + 1),
                  name: String(ent.name ?? 'Entity'),
                  tag: String(
                    ent.tag ?? (Array.isArray(ent.components) ? ent.components.join(', ') : 'Actor')
                  ),
                  position: pos,
                  velocity: vel,
                };
              });

              const rawAudit = Array.isArray(rawState.permission_audit_log)
                ? (rawState.permission_audit_log as Array<Record<string, unknown>>)
                : Array.isArray(rawState.audit_logs)
                ? (rawState.audit_logs as Array<Record<string, unknown>>)
                : [];

              const auditList = rawAudit.map((entry) => ({
                allowed:
                  typeof entry.allowed === 'boolean'
                    ? entry.allowed
                    : String(entry.status ?? 'APPROVED') === 'APPROVED',
                subject: String(entry.subject ?? entry.agent ?? 'engine'),
                action: String(
                  entry.target ? `${entry.action}(${entry.target})` : entry.action ?? 'op'
                ),
                reason: String(entry.reason ?? ''),
              }));

              return (
                <div
                  data-testid="agi-engine-inspector"
                  className="pt-3 border-t border-slate-200 dark:border-[#2b2b2b] space-y-3"
                >
                  <button
                    type="button"
                    onClick={() => setShowAdvancedRuntime((v) => !v)}
                    className="w-full flex items-center justify-between text-left"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-slate-900 dark:text-[#e5e5e5]">
                        World & Agent Simulation State
                      </span>
                      <span className="text-slate-400 dark:text-[#6e7681]" aria-hidden="true">
                        ·
                      </span>
                      <span className="font-mono tabular-nums text-slate-500 dark:text-[#969696]">
                        {simTicks} ticks ({simTimeSec.toFixed(2)}s) · Checksum {checksumDisplay}
                      </span>
                    </div>
                    {showAdvancedRuntime ? (
                      <ChevronUp className="w-4 h-4 text-slate-400" />
                    ) : (
                      <ChevronDown className="w-4 h-4 text-slate-400" />
                    )}
                  </button>

                  {showAdvancedRuntime && (
                    <div className="space-y-4">
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
                        <div className="space-y-1">
                          <div className="text-slate-500 dark:text-[#969696] font-medium">
                            Worlds ({worldsList.length})
                          </div>
                          {worldsList.map((w, idx) => (
                            <div key={String(w.name ?? idx)} className="font-mono space-y-0.5">
                              <div className="text-[#0078d4] dark:text-[#4fc1ff] font-semibold">
                                {String(w.name)}
                              </div>
                              <div className="text-slate-500 dark:text-[#969696]">
                                physics: {String(w.physics ?? 'enabled')} · terrain:{' '}
                                {String(w.terrain ?? w.environment ?? 'procedural')}
                              </div>
                            </div>
                          ))}
                        </div>

                        <div className="space-y-1">
                          <div className="text-slate-500 dark:text-[#969696] font-medium">
                            AGI Agents ({agentsList.length})
                          </div>
                          {agentsList.map((ag, idx) => (
                            <div key={String(ag.name ?? idx)} className="font-mono space-y-0.5">
                              <div className="text-emerald-700 dark:text-emerald-400 font-semibold">
                                {String(ag.name)} · {String(ag.control ?? 'sandboxed')}
                              </div>
                              <div
                                className="text-slate-500 dark:text-[#969696] truncate"
                                title={String(ag.goal)}
                              >
                                goal: {String(ag.goal)} ({String(ag.memory_count ?? 0)} memories)
                              </div>
                            </div>
                          ))}
                        </div>

                        <div className="space-y-1">
                          <div className="text-slate-500 dark:text-[#969696] font-medium">
                            Autonomous NPCs ({npcsList.length})
                          </div>
                          {npcsList.map((npc, idx) => (
                            <div key={String(npc.name ?? idx)} className="font-mono space-y-0.5">
                              <div className="text-amber-700 dark:text-amber-300 font-semibold">
                                {String(npc.name)}
                              </div>
                              <div
                                className="text-slate-500 dark:text-[#969696] truncate"
                                title={String(npc.last_action ?? npc.last_decision ?? '')}
                              >
                                {String(npc.last_action ?? npc.last_decision ?? 'active')}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      {entitiesList.length > 0 && (
                        <div className="border border-slate-200 dark:border-[#2b2b2b] rounded overflow-x-auto">
                          <table className="w-full text-left border-collapse font-mono text-xs">
                            <thead>
                              <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                                <th className="py-2 px-3 font-medium">ID</th>
                                <th className="py-2 px-3 font-medium">Entity</th>
                                <th className="py-2 px-3 font-medium">Components</th>
                                <th className="py-2 px-3 font-medium text-right">Position</th>
                                <th className="py-2 px-3 font-medium text-right">Velocity</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                              {entitiesList.map((ent) => (
                                <tr
                                  key={ent.id}
                                  className="hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/60"
                                >
                                  <td className="py-1.5 px-3 text-slate-400">#{ent.id}</td>
                                  <td className="py-1.5 px-3 text-[#0078d4] dark:text-[#4fc1ff] font-medium">
                                    {ent.name}
                                  </td>
                                  <td className="py-1.5 px-3 text-slate-600 dark:text-[#cccccc]">
                                    {ent.tag}
                                  </td>
                                  <td className="py-1.5 px-3 text-right text-emerald-700 dark:text-emerald-400 tabular-nums">
                                    ({ent.position.map((v) => Number(v).toFixed(1)).join(', ')})
                                  </td>
                                  <td className="py-1.5 px-3 text-right text-slate-500 dark:text-[#969696] tabular-nums">
                                    ({ent.velocity.map((v) => Number(v).toFixed(1)).join(', ')})
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}

                      {auditList.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-slate-500 dark:text-[#969696] font-medium">
                            Sandbox Permission Audit ({auditList.length})
                          </div>
                          <div className="divide-y divide-slate-200 dark:divide-[#2b2b2b] border border-slate-200 dark:border-[#2b2b2b] rounded">
                            {auditList.map((entry, idx) => (
                              <div
                                key={idx}
                                className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 font-mono text-xs"
                              >
                                <div className="flex items-center gap-2">
                                  <span
                                    className={
                                      entry.allowed
                                        ? 'text-emerald-700 dark:text-emerald-400 font-semibold'
                                        : 'text-red-600 dark:text-red-400 font-semibold'
                                    }
                                  >
                                    {entry.allowed ? 'ALLOWED' : 'BLOCKED'}
                                  </span>
                                  <span className="text-slate-900 dark:text-[#e5e5e5]">
                                    {entry.subject}
                                  </span>
                                  <span className="text-slate-500 dark:text-[#969696]">
                                    {entry.action}
                                  </span>
                                </div>
                                <span className="text-slate-400 dark:text-[#858585]">
                                  {entry.reason}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })()}

            {/* Runtime Variables Table */}
            {report.execution && Object.keys(report.execution.globals).length > 0 && (
              <div className="pt-3 border-t border-slate-200 dark:border-[#2b2b2b] space-y-2">
                <div className="font-semibold text-slate-800 dark:text-[#e5e5e5]">
                  Variables in Memory
                </div>
                <div className="border border-slate-200 dark:border-[#2b2b2b] rounded overflow-x-auto">
                  <table className="w-full text-left border-collapse text-xs font-mono">
                    <thead>
                      <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                        <th className="py-2 px-3 font-medium">Variable</th>
                        <th className="py-2 px-3 font-medium">Value</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                      {Object.entries(report.execution.globals).map(([name, val]) => (
                        <tr key={name} className="hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/60">
                          <td className="py-1.5 px-3 text-[#0078d4] dark:text-[#4fc1ff] font-medium">
                            {name}
                          </td>
                          <td className="py-1.5 px-3 text-slate-800 dark:text-[#cccccc] tabular-nums">
                            {val}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === 'problems' && (
          <div className="space-y-2">
            {report.diagnostics.length === 0 ? (
              <div className="flex items-center gap-2 py-6 text-slate-500 dark:text-[#969696]">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                <span>No problems detected in {report.filename}.</span>
              </div>
            ) : (
              report.diagnostics.map((d, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => onJumpToLine(d.line)}
                  className="w-full text-left p-3 rounded border border-red-200 dark:border-red-900/50 bg-red-50/70 dark:bg-red-950/20 hover:bg-red-100/70 dark:hover:bg-red-950/35 transition-colors space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-medium text-red-700 dark:text-red-300">
                      <AlertCircle className="w-4 h-4 shrink-0" />
                      <span>{d.message}</span>
                    </div>
                    <span className="font-mono text-slate-500 dark:text-[#969696] tabular-nums shrink-0">
                      {d.stage}Error · Ln {d.line}, Col {d.column}
                    </span>
                  </div>
                  {d.source_line && (
                    <div className="font-mono text-[11px] text-slate-600 dark:text-[#9da5b4] pl-6 truncate">
                      {d.source_line}
                    </div>
                  )}
                </button>
              ))
            )}
          </div>
        )}

        {activeTab === 'terminal' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={onRunProgram}
                  className="px-3 py-1.5 rounded bg-[#0078d4] hover:bg-[#106ebe] text-white font-mono text-xs transition-colors whitespace-nowrap shrink-0"
                >
                  obs run
                </button>
                <button
                  type="button"
                  onClick={() => onRunCliCommand('check')}
                  className="px-3 py-1.5 rounded border border-slate-300 dark:border-[#3c3c3c] text-slate-700 dark:text-[#cccccc] hover:bg-slate-100 dark:hover:bg-[#2a2d2e] font-mono text-xs transition-colors whitespace-nowrap shrink-0"
                >
                  obs check
                </button>
                <button
                  type="button"
                  onClick={() => onRunCliCommand('fmt')}
                  className="px-3 py-1.5 rounded border border-slate-300 dark:border-[#3c3c3c] text-slate-700 dark:text-[#cccccc] hover:bg-slate-100 dark:hover:bg-[#2a2d2e] font-mono text-xs transition-colors whitespace-nowrap shrink-0"
                >
                  obs fmt
                </button>
                <button
                  type="button"
                  onClick={() => onRunCliCommand('build')}
                  className="px-3 py-1.5 rounded border border-slate-300 dark:border-[#3c3c3c] text-slate-700 dark:text-[#cccccc] hover:bg-slate-100 dark:hover:bg-[#2a2d2e] font-mono text-xs transition-colors whitespace-nowrap shrink-0"
                >
                  obs build
                </button>
                <button
                  type="button"
                  onClick={() => onRunCliCommand('debug')}
                  className="px-3 py-1.5 rounded border border-slate-300 dark:border-[#3c3c3c] text-slate-700 dark:text-[#cccccc] hover:bg-slate-100 dark:hover:bg-[#2a2d2e] font-mono text-xs transition-colors whitespace-nowrap shrink-0"
                >
                  obs debug
                </button>
              </div>
              {cliOutput && (
                <button
                  type="button"
                  onClick={onClearCliOutput}
                  className="flex items-center gap-1 text-slate-500 hover:text-slate-800 dark:text-[#969696] dark:hover:text-white"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Clear</span>
                </button>
              )}
            </div>

            {cliOutput ? (
              <pre className="p-3.5 rounded bg-[#f8f8f8] dark:bg-[#141414] border border-slate-200 dark:border-[#2b2b2b] font-mono text-xs text-slate-800 dark:text-[#d4d4d4] overflow-x-auto whitespace-pre-wrap">
                {cliOutput}
              </pre>
            ) : (
              <div className="flex items-center gap-2 py-4 text-slate-500 dark:text-[#969696]">
                <Terminal className="w-4 h-4" />
                <span>
                  Click any OBSTACLE CLI command above to check types, format code, build OBIR, or
                  inspect debug info.
                </span>
              </div>
            )}
          </div>
        )}

        {activeTab === 'tokens' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-slate-500 dark:text-[#969696]">
                Lexer token stream with exact line and column tracking.
              </div>
              <div className="flex items-center gap-1 p-0.5 bg-slate-100 dark:bg-[#252526] rounded border border-slate-200 dark:border-[#3c3c3c]">
                <button
                  type="button"
                  onClick={() => setTokenFilter('all')}
                  className={`px-2.5 py-1 text-xs rounded transition-colors whitespace-nowrap shrink-0 ${
                    tokenFilter === 'all'
                      ? 'bg-white dark:bg-[#37373d] text-slate-900 dark:text-white font-medium'
                      : 'text-slate-500 dark:text-[#969696]'
                  }`}
                >
                  All ({report.tokens.length})
                </button>
                <button
                  type="button"
                  onClick={() => setTokenFilter('code')}
                  className={`px-2.5 py-1 text-xs rounded transition-colors whitespace-nowrap shrink-0 ${
                    tokenFilter === 'code'
                      ? 'bg-white dark:bg-[#37373d] text-slate-900 dark:text-white font-medium'
                      : 'text-slate-500 dark:text-[#969696]'
                  }`}
                >
                  Code Only
                </button>
              </div>
            </div>

            <div className="border border-slate-200 dark:border-[#2b2b2b] rounded overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs font-mono">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                    <th className="py-2 px-3 text-right font-medium">#</th>
                    <th className="py-2 px-3 font-medium">Token</th>
                    <th className="py-2 px-3 font-medium">Text</th>
                    <th className="py-2 px-3 font-medium">Value</th>
                    <th className="py-2 px-3 text-right font-medium">Line:Col</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                  {filteredTokens.map((tok, idx) => (
                    <tr
                      key={`${tok.line}-${tok.column}-${idx}`}
                      onClick={() => onJumpToLine(tok.line)}
                      className="cursor-pointer hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/60"
                    >
                      <td className="py-1.5 px-3 text-right text-slate-400 tabular-nums">
                        {idx + 1}
                      </td>
                      <td className="py-1.5 px-3 text-[#0078d4] dark:text-[#4fc1ff] font-medium">
                        {tok.type}
                      </td>
                      <td className="py-1.5 px-3 text-slate-800 dark:text-[#cccccc]">
                        {tok.lexeme || 'EOF'}
                      </td>
                      <td className="py-1.5 px-3 text-emerald-700 dark:text-emerald-400 tabular-nums">
                        {tok.literal !== null && tok.literal !== undefined
                          ? JSON.stringify(tok.literal)
                          : '—'}
                      </td>
                      <td className="py-1.5 px-3 text-right text-slate-500 dark:text-[#858585] tabular-nums">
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
          <div>
            {report.ast ? (
              <ASTNodeItem node={report.ast} />
            ) : (
              <div className="py-6 text-slate-500 dark:text-[#969696]">
                Fix the syntax error in the Problems tab to inspect the parsed Syntax Tree.
              </div>
            )}
          </div>
        )}

        {activeTab === 'symbols' && (
          <div>
            {nonBuiltinSymbols.length > 0 ? (
              <div className="border border-slate-200 dark:border-[#2b2b2b] rounded overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs font-mono">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-[#2b2b2b] bg-[#f8f8f8] dark:bg-[#252526] text-slate-500 dark:text-[#969696]">
                      <th className="py-2 px-3 font-medium">Name</th>
                      <th className="py-2 px-3 font-medium">Kind</th>
                      <th className="py-2 px-3 font-medium">Type</th>
                      <th className="py-2 px-3 font-medium">Mutability</th>
                      <th className="py-2 px-3 font-medium">Scope</th>
                      <th className="py-2 px-3 text-right font-medium">Line:Col</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-[#2b2b2b]">
                    {nonBuiltinSymbols.map((sym, idx) => (
                      <tr
                        key={`${sym.scope}-${sym.name}-${idx}`}
                        onClick={() => onJumpToLine(sym.line)}
                        className="cursor-pointer hover:bg-slate-50 dark:hover:bg-[#2a2d2e]/60"
                      >
                        <td className="py-1.5 px-3 text-slate-900 dark:text-white font-semibold">
                          {sym.name}
                        </td>
                        <td className="py-1.5 px-3 text-slate-600 dark:text-[#cccccc]">
                          {sym.kind}
                        </td>
                        <td className="py-1.5 px-3 text-[#0078d4] dark:text-[#4fc1ff]">
                          {sym.kind === 'function'
                            ? `(${sym.param_types.join(', ')}) -> ${sym.type}`
                            : sym.type}
                        </td>
                        <td className="py-1.5 px-3 text-slate-600 dark:text-[#cccccc]">
                          {sym.kind === 'variable'
                            ? sym.mutable
                              ? 'mutable'
                              : 'immutable'
                            : '—'}
                        </td>
                        <td className="py-1.5 px-3 text-slate-500 dark:text-[#858585]">
                          {sym.scope}
                        </td>
                        <td className="py-1.5 px-3 text-right text-slate-500 dark:text-[#858585] tabular-nums">
                          {sym.line}:{sym.column}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="py-6 text-slate-500 dark:text-[#969696]">
                No user variables or functions declared yet.
              </div>
            )}
          </div>
        )}

        {activeTab === 'obir' && (
          <div>
            {report.obir ? (
              <pre className="p-3.5 rounded bg-[#f8f8f8] dark:bg-[#141414] border border-slate-200 dark:border-[#2b2b2b] font-mono text-xs text-slate-800 dark:text-[#d4d4d4] overflow-x-auto leading-relaxed">
                {report.obir.text}
              </pre>
            ) : (
              <div className="py-6 text-slate-500 dark:text-[#969696]">
                OBIR intermediate code is generated once syntax and type checks pass.
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
