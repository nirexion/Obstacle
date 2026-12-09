import test from 'node:test';
import assert from 'node:assert/strict';
import { Lexer } from './lexer';
import { TokenType } from './types';
import { compileAndRunObstacle, runAutomatedCompilerTestSuite } from './compiler';

test('Lexer tokenizes hello.obs with INDENT, DEDENT, and ARROW tokens', () => {
  const src =
    'module HelloWorld\n\nfn main() -> Void:\n    let name: String = "OBSTACLE"\n    print("Welcome to " + name)\n\nmain()\n';
  const tokens = new Lexer(src, 'hello.obs').tokenize();
  assert.equal(tokens[0].type, TokenType.MODULE);
  assert.equal(tokens[1].lexeme, 'HelloWorld');
  assert.ok(tokens.some((t) => t.type === TokenType.INDENT));
  assert.ok(tokens.some((t) => t.type === TokenType.DEDENT));
  assert.ok(tokens.some((t) => t.type === TokenType.ARROW));
  assert.equal(tokens[tokens.length - 1].type, TokenType.EOF);
});

test('Acceptance Test 1: x + y integer arithmetic outputs 30', () => {
  const src = 'let x: Int = 10\nlet y: Int = 20\n\nprint(x + y)\n';
  const report = compileAndRunObstacle(src, 'acceptance_sum.obs');
  assert.equal(report.success, true);
  assert.equal(report.execution?.output_text, '30');
});

test('Acceptance Test 2: recursive factorial(5) outputs 120', () => {
  const src =
    'fn factorial(n: Int) -> Int:\n    if n <= 1:\n        return 1\n\n    return n * factorial(n - 1)\n\nprint(factorial(5))\n';
  const report = compileAndRunObstacle(src, 'factorial.obs');
  assert.equal(report.success, true);
  assert.equal(report.execution?.output_text, '120');
});

test('Acceptance Test 3: for i in range(5) loop outputs 0..4', () => {
  const src = 'for i in range(5):\n    print(i)\n';
  const report = compileAndRunObstacle(src, 'loops.obs');
  assert.equal(report.success, true);
  assert.deepEqual(report.execution?.stdout, ['0', '1', '2', '3', '4']);
});

test('Semantic Type Checker rejects reassignment to immutable let binding', () => {
  const src = 'let score: Int = 100\nscore = 150\n';
  const report = compileAndRunObstacle(src, 'immut.obs');
  assert.equal(report.success, false);
  assert.equal(report.diagnostics[0].stage, 'Semantic');
  assert.match(report.diagnostics[0].message, /immutable binding 'score'/);
});

test('Semantic Type Checker rejects static type mismatch and undefined variables', () => {
  const r1 = compileAndRunObstacle('let age: Int = "nineteen"\n', 'type.obs');
  assert.equal(r1.success, false);
  assert.equal(r1.diagnostics[0].stage, 'Semantic');

  const r2 = compileAndRunObstacle('print(undeclared_ident + 1)\n', 'undef.obs');
  assert.equal(r2.success, false);
  assert.equal(r2.diagnostics[0].stage, 'Semantic');
});

test('Automated compiler test suite runner passes 100% of built-in checks', () => {
  const suiteResults = runAutomatedCompilerTestSuite();
  assert.ok(suiteResults.length >= 12);
  for (const tc of suiteResults) {
    assert.equal(tc.passed, true, `Expected test ${tc.name} to pass, got: ${tc.actualOutput}`);
  }
});

test('Generation 1 AGI & Game Engine: compiles world, agent, npc and runs deterministic ECS simulation', () => {
  const src = `
world FantasyWorld {
    physics: real_time
    lighting: dynamic
    environment: procedural
    npcs: autonomous_agents
}

agent Architect {
    goal: "build_game_world"
    capabilities: [perception, reasoning, memory, coding, modelling]
    control: sandboxed_engine
}

npc Guardian {
    observe: world
    plan: protect_castle
    act: dynamic
}

let e1: Entity = spawn_dynamic_actor(FantasyWorld, "GuardianKnight", 0.0, 0.0, 5.0, 1.5, 0.0, 0.5)
let cs1: Int = step_deterministic_60hz(FantasyWorld, 60)
print(FantasyWorld.physics + "|" + Architect.control + "|" + Guardian.plan)
`;
  const r1 = compileAndRunObstacle(src, 'gen1.obs');
  const r2 = compileAndRunObstacle(src, 'gen1.obs');
  assert.equal(r1.success, true);
  assert.equal(r1.execution?.output_text, 'real_time|sandboxed_engine|protect_castle');
  assert.ok(r1.execution?.engine_state);
  assert.equal(r1.execution?.engine_state?.simulation_ticks, 60);
  assert.equal(
    r1.execution?.engine_state?.deterministic_checksum,
    r2.execution?.engine_state?.deterministic_checksum
  );
});

test('Generation 1 AGI Permission Boundary: rejects unrestricted_os control mode at compile time', () => {
  const src = `
agent UnsafeAgent {
    goal: "Modify host system"
    control: unrestricted_os
}
`;
  const report = compileAndRunObstacle(src, 'unsafe_agent.obs');
  assert.equal(report.success, false);
  assert.equal(report.diagnostics[0].stage, 'Semantic');
  assert.match(report.diagnostics[0].message, /AGI Permission Boundary Violation/);
});

