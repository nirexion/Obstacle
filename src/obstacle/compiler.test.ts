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

test('Generation 2: store/change/seal, action defaults/named args, when/otherwise, match, loop, and ranges', () => {
  const src = `module Gen2Full
seal FACTOR: Int = 2

action greet(name: Text, prefix: Text = "Hi") -> Text:
    return prefix + " " + name

action main():
    store who = "Ada"
    show(greet(who))
    show(greet(prefix = "Hello", name = who))

    change sum = 0
    for i in 1..=5:
        when i == 3:
            continue
        change sum += i
    show("sum=" + ((sum * FACTOR) as Text))

    change ticks = 0
    loop 4:
        change ticks += 1
        when ticks == 3:
            break
    show("ticks=" + (ticks as Text))

    match ticks:
        1, 2 => show("low")
        3 => show("three")
        _ => show("high")

main()
`;
  const report = compileAndRunObstacle(src, 'gen2_full.obs');
  assert.equal(report.success, true, JSON.stringify(report.diagnostics));
  assert.deepEqual(report.execution?.stdout, ['Hi Ada', 'Hello Ada', 'sum=24', 'ticks=3', 'three']);
});

test('Generation 2: attempt/rescue/ensure, Result propagation (?), Text/List/Map/JSON stdlib, and builtin scoping', () => {
  const src = `module Gen2ErrorsStdlib

action div_safe(a: Int, b: Int) -> Result[Int, Text]:
    when b == 0:
        return Err("zero_div")
    return Ok(a / b)

action doubled(a: Int, b: Int) -> Result[Int, Text]:
    store q = div_safe(a, b)?
    return Ok(q * 2)

action main():
    store r1 = doubled(10, 2)
    store r2 = doubled(10, 0)
    assert_true(is_ok(r1))
    assert_true(is_err(r2))
    assert_eq(unwrap(r1), 10)
    assert_eq(unwrap_or(r2, -1), -1)

    # User variable named 'log' must not collide with math builtin log()
    change log: Text = ""
    attempt:
        change log = log + "try>"
        raise "boom"
    rescue err:
        change log = log + err.message + ">"
    ensure:
        change log = log + "done"
    show(log)

    store m = map_new()
    map_set(m, "name", text_upper(text_trim("  obstacle ")))
    store js = json_stringify(m)
    store parsed = unwrap(json_parse(js))
    show(map_get(parsed, "name"))

main()
`;
  const report = compileAndRunObstacle(src, 'gen2_errors_stdlib.obs');
  assert.equal(report.success, true, JSON.stringify(report.diagnostics));
  assert.deepEqual(report.execution?.stdout, ['try>boom>done', 'OBSTACLE']);
});

test('Generation 2: immutable store and seal reject reassignment with diagnostic hint', () => {
  const r1 = compileAndRunObstacle('store x = 10\nchange x = 20\n', 'store_immut.obs');
  assert.equal(r1.success, false);
  assert.equal(r1.diagnostics[0].stage, 'Semantic');
  assert.equal(r1.diagnostics[0].code, 'E204');
  assert.ok(r1.diagnostics[0].suggestion);

  const r2 = compileAndRunObstacle('seal MAX = 100\nchange MAX = 200\n', 'seal_immut.obs');
  assert.equal(r2.success, false);
  assert.equal(r2.diagnostics[0].code, 'E204');
});


