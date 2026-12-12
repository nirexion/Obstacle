import { ExampleProgram } from './types';

export const EXAMPLE_PROGRAMS: ExampleProgram[] = [
  {
    id: 'agi-world-simulation',
    filename: 'agi_world_simulation.obs',
    title: 'AGI Architect & Autonomous Game World Simulation (Gen 1)',
    category: 'AGI & Game Engine',
    description:
      'Generation 1 AGI + Game Engine showcase: declares world FantasyWorld, agent WorldIntelligence, and npc AncientGuardian, spawns ECS entities, builds a 3D glTF 2.0 scene graph, runs 60 deterministic 60Hz simulation frames, and executes AGI goal decomposition and vector memory search.',
    expectedOutput:
      'World: FantasyWorld | AI: WorldIntelligence | Ticks: 60\nGuardian Pos: (12.0, 0.0, 19.0) | Dist: 16.5831\nAGI Plan Score: 0.94 | Memories: 2\nNPC Action: patrol_and_defend(target=player_approaching_sanctuary)\nScene Nodes: 3 | Checksum: 2150618732',
    source: `module AgiWorldSimulation

import math
import ecs
import scene
import simulation
import ai

world FantasyWorld {
    terrain: procedural
    weather: dynamic
    physics: enabled
    ai_controller: WorldIntelligence
}

agent WorldIntelligence {
    capabilities: [perception, reasoning, memory, planning, decision_making]
    observe: world
    control: permitted_entities
    goal: "Maintain a believable and evolving world"
}

npc AncientGuardian {
    intelligence: adaptive
    memory: episodic
    perception: [player, environment, sound, events]
    behavior: autonomous
}

world_bind_agent(FantasyWorld, WorldIntelligence)
let guardian_entity: Entity = world_register_npc(FantasyWorld, AncientGuardian, 10.0, 0.0, 20.0)
ecs_set_velocity(FantasyWorld, guardian_entity, 2.0, 0.0, -1.0)

let scout_entity: Entity = spawn_dynamic_actor(FantasyWorld, "ForestScout", -5.0, 0.0, 12.0, 1.5, 0.0, 0.5)

let state_hash: Int = step_deterministic_60hz(FantasyWorld, 60)
let guardian_pos: Vec3 = ecs_get_position(FantasyWorld, guardian_entity)
let dist_between: Float64 = vec3_distance(guardian_pos, ecs_get_position(FantasyWorld, scout_entity))

let plan_score: Float64 = plan_and_score(WorldIntelligence, WorldIntelligence.goal)
memory_store(WorldIntelligence, "episodic", "ep_guardian_patrol", "AncientGuardian patrolled northern forest sanctuary")
memory_store(WorldIntelligence, "semantic", "lore_sanctuary", "Ancient monoliths stabilize dynamic weather")
let recalled_hits: List[String] = memory_search(WorldIntelligence, "forest sanctuary guardian")
let tool_status: String = agent_execute_tool(WorldIntelligence, "spawn_weather_front", "NorthernSanctuary")
let npc_action: String = npc_perceive_and_act(AncientGuardian, FantasyWorld, "player_approaching_sanctuary")

let stage: Scene = create_default_stage("FantasySanctuaryStage")
scene_add_node(stage, "AncientGuardianMesh", "RiggedGuardian", guardian_pos.x, guardian_pos.y, guardian_pos.z)

print("World: " + FantasyWorld.name + " | AI: " + FantasyWorld.ai_controller + " | Ticks: " + str(FantasyWorld.tick_count))
print("Guardian Pos: (" + str(guardian_pos.x) + ", " + str(guardian_pos.y) + ", " + str(guardian_pos.z) + ") | Dist: " + str(dist_between))
print("AGI Plan Score: " + str(plan_score) + " | Memories: " + str(WorldIntelligence.memory_count))
print("NPC Action: " + npc_action)
print("Scene Nodes: " + str(scene_node_count(stage)) + " | Checksum: " + str(state_hash))
`,
  },
  {
    id: 'v1-showcase',
    filename: 'v1_showcase.obs',
    title: 'OBSTACLE Language Specification v1.0 Showcase (store / change / seal / action / own / network / entity)',
    category: 'Acceptance',
    description:
      'Complete OBSTACLE v1.0 language showcase: store/change/seal declarations, generic actions, when/otherwise & match pattern matching, 1..=4 inclusive range loop, borrow/release memory safety, attempt/rescue/ensure error propagation, agent ResearchAssistant, network Classifier, world AdventureGame, and entity Player.',
    expectedOutput:
      'Commander: Nirexion | Level: 10/99\nHealth: 90.0 | Calc: 30.0\nStatus: Optimal\nTier: Architect\nRange 1..=4 sum: 10\nBorrowed resource: GPU_Mesh_Buffer_01\nLoaded settings: vulkan_high_precision\nOBSTACLE v1.0 execution verified',
    source: `module ObstacleV1Showcase

import core
import math
import ai
import neural
import game

seal MAX_LEVEL: Int32 = 99

data HeroStats:
    power: Float32
    defense: Float32

interface CombatReady:
    action score() -> Float32

implement CombatReady for HeroStats:
    action score() -> Float32:
        return 150.0

agent ResearchAssistant:
    memory:
        working: enabled
        persistent: enabled
    reasoning:
        planning: enabled
        reflection: enabled
    capabilities:
        allow document_analysis
        allow web_search
    autonomy: supervised
    goal:
        research("Artificial intelligence")

network Classifier:
    architecture: Transformer
    input:
        image: Tensor<Float32, [Batch, 3, 224, 224]>
    output:
        classification: Classification
    training:
        optimizer: AdamW
        epochs: 10

world AdventureGame:
    scene MainScene
    settings:
        target_fps: 60
        physics_rate: 120
        rendering: vulkan

entity Player:
    component Transform:
        position: Vector<Float32, 3>(0.0, 0.0, 0.0)
    component Health:
        current: 100
        maximum: 100

action calculate<T>(a: Float32, b: Float32) -> Float32:
    return a + b

action load_settings() -> Result<Text, Text>:
    return Ok("vulkan_high_precision")

action main():
    store username: Text = "Nirexion"
    store level = 10
    change health: Float32 = 100.0
    change health = health - 10.0

    store calc_total = calculate<Float32>(10.0, 20.0)
    show("Commander: " + username + " | Level: " + (level as Text) + "/" + (MAX_LEVEL as Text))
    show("Health: " + (health as Text) + " | Calc: " + (calc_total as Text))

    when health >= 80.0:
        show("Status: Optimal")
    otherwise:
        show("Status: Damaged")

    match level:
        1 => show("Tier: Novice")
        10 => show("Tier: Architect")
        otherwise => show("Tier: Legend")

    change loop_acc = 0
    for step in 1..=4:
        change loop_acc += step
    show("Range 1..=4 sum: " + (loop_acc as Text))

    store buffer = "GPU_Mesh_Buffer_01"
    store borrowed_view = borrow buffer
    show("Borrowed resource: " + borrowed_view)

    store temp_handle = "Transient_Cache"
    release temp_handle

    attempt:
        store active_cfg = load_settings()?
        show("Loaded settings: " + active_cfg)
    rescue error:
        show("Error: " + error.message)
    ensure:
        show("OBSTACLE v1.0 execution verified")
`,
  },
  {
    id: 'gen2-basics',
    filename: 'gen2_basics.obs',
    title: 'Tutorial: Generation 2 Basics (store / change / seal / action / match / loop)',
    category: 'Tutorial',
    description:
      'Beginner-friendly OBSTACLE Generation 2 starter: immutable store, mutable change, constant seal, default action parameters, when/otherwise, match pattern matching, and 1..=5 inclusive ranges.',
    expectedOutput:
      'Hello, Ada! (OBSTACLE v2)\nLevel: Architect | Sum 1..=5: 15\nLoop count: 3',
    source: `module Gen2Basics

seal VERSION: Int = 2

action greet(name: Text, prefix: Text = "Hello") -> Text:
    return prefix + ", " + name + "! (OBSTACLE v" + (VERSION as Text) + ")"

action rank_for(score: Int) -> Text:
    when score >= 90:
        return "Architect"
    otherwise when score >= 70:
        return "Builder"
    otherwise:
        return "Explorer"

action main():
    store player = "Ada"
    show(greet(player))

    change total = 0
    for n in 1..=5:
        change total += n

    store tier = rank_for(95)
    match tier:
        "Architect" => show("Level: Architect | Sum 1..=5: " + (total as Text))
        _ => show("Level: Other")

    change ticks = 0
    loop 3:
        change ticks += 1
    show("Loop count: " + (ticks as Text))

main()
`,
  },
  {
    id: 'gen2-collections-errors',
    filename: 'gen2_collections_and_errors.obs',
    title: 'Tutorial: Collections, JSON & Safe Error Recovery (attempt / rescue / Result)',
    category: 'Tutorial',
    description:
      'Demonstrates Generation 2 Maps, Lists, Text helpers, JSON serialization/parsing, Result propagation with ?, and attempt/rescue/ensure error handling.',
    expectedOutput:
      'Tags: OBSTACLE | RUST | CPP\nConfig JSON: {"lang":"OBSTACLE","gen":2}\nSafe divide: 5\nCaught error: Cannot divide by zero\nCleanup complete',
    source: `module Gen2CollectionsAndErrors

action safe_divide(a: Int, b: Int) -> Result[Int, Text]:
    when b == 0:
        return Err("Cannot divide by zero")
    return Ok(a / b)

action main():
    store raw = "  obstacle, rust, cpp  "
    store parts = text_split(text_upper(text_trim(raw)), ", ")
    show("Tags: " + text_join(parts, " | "))

    store cfg = map_new()
    map_set(cfg, "lang", "OBSTACLE")
    map_set(cfg, "gen", 2)
    store encoded = json_stringify(cfg)
    show("Config JSON: " + encoded)

    store ok_val = safe_divide(10, 2)
    show("Safe divide: " + str(unwrap(ok_val)))

    attempt:
        store _bad = safe_divide(10, 0)?
    rescue err:
        show("Caught error: " + err.message)
    ensure:
        show("Cleanup complete")

main()
`,
  },
  {
    id: 'hello',
    filename: 'hello.obs',
    title: 'Hello World Module',
    category: 'Acceptance',
    description: 'Canonical OBSTACLE module declaration, typed Void function, immutable String binding, and entrypoint invocation.',
    expectedOutput: 'Welcome to OBSTACLE',
    source: `module HelloWorld

fn main() -> Void:
    let name: String = "OBSTACLE"
    print("Welcome to " + name)

main()
`,
  },
  {
    id: 'variables-reassignment',
    filename: 'variables_reassignment.obs',
    title: 'Variables & Compound Reassignment',
    category: 'General Computing',
    description: 'Verifies immutable let bindings vs mutable mut bindings and compound assignment operators (=, +=, -=, *=).',
    expectedOutput: 'OBSTACLE v1\nFinal score: 320',
    source: `module VariablesDemo

let language: String = "OBSTACLE"
let version: Int = 1
mut score: Int = 100

score = score + 50
score += 25
score -= 15
score *= 2

print(language + " v" + str(version))
print("Final score: " + str(score))
`,
  },
  {
    id: 'arithmetic-precedence',
    filename: 'arithmetic_precedence.obs',
    title: 'Arithmetic & Operator Precedence',
    category: 'General Computing',
    description: 'Verifies precedence hierarchy: parentheses () > exponentiation ** > unary -/+ > multiplicative *,/,% > additive +,-.',
    expectedOutput: '2 + 3 * 4 = 14\n(2 + 3) * 4 = 20\n2 * 3 ** 2 = 18\n17 % 5 + -3 = -1',
    source: `module ArithmeticPrecedence

# Multiplication binds tighter than addition: 2 + 3 * 4 == 14
let prec1: Int = 2 + 3 * 4

# Parentheses override precedence: (2 + 3) * 4 == 20
let prec2: Int = (2 + 3) * 4

# Exponentiation binds tighter than multiplication: 2 * 3 ** 2 == 18
let prec3: Int = 2 * 3 ** 2

# Modulo and unary minus: 17 % 5 + -3 == -1
let prec4: Int = 17 % 5 + -3

print("2 + 3 * 4 = " + str(prec1))
print("(2 + 3) * 4 = " + str(prec2))
print("2 * 3 ** 2 = " + str(prec3))
print("17 % 5 + -3 = " + str(prec4))
`,
  },
  {
    id: 'conditionals',
    filename: 'conditionals.obs',
    title: 'Conditional Branching (if / elif / else)',
    category: 'General Computing',
    description: 'Verifies multi-branch if/elif/else control flow and short-circuit boolean logic (and, or, not) lowered to OBIR branches.',
    expectedOutput: 'Rank S (Bonus)\nRank A\nRank B\nRank C',
    source: `module ConditionalsDemo

fn classify_score(score: Int, bonus_active: Bool) -> String:
    if score >= 100 and bonus_active:
        return "Rank S (Bonus)"
    elif score >= 100 and not bonus_active:
        return "Rank A"
    elif score >= 50 or bonus_active:
        return "Rank B"
    else:
        return "Rank C"

print(classify_score(120, true))
print(classify_score(120, false))
print(classify_score(40, true))
print(classify_score(20, false))
`,
  },
  {
    id: 'nested-blocks',
    filename: 'nested_blocks.obs',
    title: 'Nested Indentation Blocks (4 Levels)',
    category: 'General Computing',
    description: 'Verifies 4 levels of nested INDENT/DEDENT lexical block boundaries across for, if/else, and while constructs.',
    expectedOutput: 'Nested block total: 51',
    source: `module NestedIndentation

mut total: Int = 0

for row in range(1, 4):
    if row % 2 == 1:
        for col in range(1, 3):
            if col == 2:
                total += row * 10 + col
            else:
                total += row
    else:
        mut k: Int = 2
        while k > 0:
            total += k
            k -= 1

print("Nested block total: " + str(total))
`,
  },
  {
    id: 'loops',
    filename: 'loops.obs',
    title: 'Range Iteration Loop (0..4)',
    category: 'Acceptance',
    description: 'Milestone 11 loop acceptance program iterating over range(5) via OBIR ITER_LEN and INDEX_GET.',
    expectedOutput: '0\n1\n2\n3\n4',
    source: `for i in range(5):
    print(i)
`,
  },
  {
    id: 'factorial',
    filename: 'factorial.obs',
    title: 'Recursive Factorial (factorial(5) = 120)',
    category: 'Acceptance',
    description: 'Milestone 11 recursive function acceptance program executing recursive CALL frames in the OBIR Virtual Machine.',
    expectedOutput: '120',
    source: `fn factorial(n: Int) -> Int:
    if n <= 1:
        return 1

    return n * factorial(n - 1)

print(factorial(5))
`,
  },
  {
    id: 'custom-types',
    filename: 'custom_types.obs',
    title: 'Custom Struct Types & Mutability',
    category: 'General Computing',
    description: 'Demonstrates user-defined `type User`, immutable `let` vs mutable `mut` bindings, and conditional control flow.',
    expectedOutput: 'User(name: Nirexion, age: 19)\nSuccess: score reached 150',
    source: `module UserDomain

type User:
    name: String
    age: Int

let developer: User = User("Nirexion", 19)
print(developer)

mut score: Int = 100
score = score + 50

if score >= 100:
    print("Success: score reached " + str(score))
else:
    print("Continue")
`,
  },
  {
    id: 'tensor-intelligence',
    filename: 'tensor_ops.obs',
    title: 'OBSTACLE Intelligence — Native Tensor Operations',
    category: 'AI & Tensors',
    description: 'First-class Tensor creation, elementwise linear combination (weights * inputs + bias), and dot-product contraction (@).',
    expectedOutput: 'Activated layer: Tensor([2.5, 6.5, 12.5])\nDot contraction: 20.0',
    source: `module ObstacleIntelligence

let inputs: Tensor = tensor([1.0, 2.0, 3.0])
let weights: Tensor = tensor([2.0, 3.0, 4.0])
let bias: Tensor = tensor([0.5, 0.5, 0.5])

let layer_out: Tensor = inputs * weights + bias
let contraction: Float64 = inputs @ weights

print("Activated layer: " + str(layer_out))
print("Dot contraction: " + str(contraction))
`,
  },
  {
    id: 'diag-type-mismatch',
    filename: 'err_type_mismatch.obs',
    title: 'Diagnostic Check — Static Type Error',
    category: 'Diagnostics',
    description: 'Demonstrates static type validation catching incompatible assignment between String and Int.',
    expectedOutput: '[SemanticError] err_type_mismatch.obs:3:1: Type mismatch',
    source: `module TypeErrorCheck

let age: Int = "nineteen"
print(age)
`,
  },
  {
    id: 'diag-undefined-var',
    filename: 'err_undefined_var.obs',
    title: 'Diagnostic Check — Undefined Variable',
    category: 'Diagnostics',
    description: 'Demonstrates static scope resolution catching an undeclared identifier with exact line and column.',
    expectedOutput: '[SemanticError] err_undefined_var.obs:4:21: Undefined identifier',
    source: `module UndefinedVarCheck

let known_value: Int = 42
print(known_value + undeclared_variable)
`,
  },
  {
    id: 'diag-invalid-syntax',
    filename: 'err_invalid_syntax.obs',
    title: 'Diagnostic Check — Invalid Syntax',
    category: 'Diagnostics',
    description: 'Demonstrates recursive-descent parser reporting a missing closing parenthesis before return arrow.',
    expectedOutput: "[ParseError] err_invalid_syntax.obs:3:29: Expected ')'",
    source: `module InvalidSyntaxCheck

fn calculate(a: Int, b: Int -> Int:
    return a + b
`,
  },
  {
    id: 'diag-runtime-div-zero',
    filename: 'err_runtime_div_zero.obs',
    title: 'Diagnostic Check — Runtime Division by Zero (OBIR VM)',
    category: 'Diagnostics',
    description: 'Demonstrates OBIR Virtual Machine catching a dynamic division-by-zero error with source line tracking.',
    expectedOutput: '[RuntimeError] err_runtime_div_zero.obs:7:7: Division by zero',
    source: `module RuntimeDivZeroCheck

let numerator: Int = 100
mut denominator: Int = 5
denominator = denominator - 5

print(numerator / denominator)
`,
  },
];

export const FORMAL_EBNF_GRAMMAR = `(* ========================================================================== *)
(* OBSTACLE Programming Language — Formal EBNF Grammar (v0.1.0)               *)
(* File Extension: .obs | Intermediate Representation: OBIR                   *)
(* ========================================================================== *)

program            = { NEWLINE } , [ module_decl ] , { top_level_stmt } , EOF ;

module_decl        = "module" , IDENTIFIER , NEWLINE ;

top_level_stmt     = fn_decl
                   | type_decl
                   | statement ;

(* --- Declarations --- *)

fn_decl            = "fn" , IDENTIFIER , "(" , [ param_list ] , ")" , [ "->" , type_expr ] , ":" , NEWLINE ,
                     INDENT , { statement } , DEDENT ;

param_list         = param , { "," , param } ;
param              = IDENTIFIER , ":" , type_expr ;

type_decl          = "type" , IDENTIFIER , ":" , NEWLINE ,
                     INDENT , field_decl , { field_decl } , DEDENT ;

field_decl         = IDENTIFIER , ":" , type_expr , NEWLINE ;

var_decl           = ( "let" | "mut" ) , IDENTIFIER , [ ":" , type_expr ] , "=" , expression , NEWLINE ;

(* --- Type Expressions --- *)

type_expr          = base_type , [ "[" , type_arg_list , "]" ] ;
type_arg_list      = type_expr , { "," , type_expr } ;

base_type          = "Int" | "Int8" | "Int16" | "Int32" | "Int64"
                   | "Float" | "Float16" | "Float32" | "Float64"
                   | "Bool" | "String" | "Char" | "Byte" | "Void"
                   | "List" | "Array" | "Map" | "Set" | "Tuple"
                   | "Optional" | "Result" | "Tensor"
                   | IDENTIFIER ;

(* --- Statements --- *)

statement          = var_decl
                   | assignment_stmt
                   | if_stmt
                   | for_stmt
                   | while_stmt
                   | return_stmt
                   | break_stmt
                   | continue_stmt
                   | expr_stmt ;

assignment_stmt    = lvalue , assign_op , expression , NEWLINE ;
lvalue             = IDENTIFIER , { "." , IDENTIFIER | "[" , expression , "]" } ;
assign_op          = "=" | "+=" | "-=" | "*=" | "/=" ;

if_stmt            = "if" , expression , ":" , NEWLINE ,
                     INDENT , { statement } , DEDENT ,
                     { "elif" , expression , ":" , NEWLINE , INDENT , { statement } , DEDENT } ,
                     [ "else" , ":" , NEWLINE , INDENT , { statement } , DEDENT ] ;

for_stmt           = "for" , IDENTIFIER , "in" , expression , ":" , NEWLINE ,
                     INDENT , { statement } , DEDENT ;

while_stmt         = "while" , expression , ":" , NEWLINE ,
                     INDENT , { statement } , DEDENT ;

return_stmt        = "return" , [ expression ] , NEWLINE ;
expr_stmt          = expression , NEWLINE ;

(* --- Expressions (Precedence climbing) --- *)

expression         = logic_or ;
logic_or           = logic_and , { "or" , logic_and } ;
logic_and          = logic_not , { "and" , logic_not } ;
logic_not          = [ "not" ] , equality ;
equality           = comparison , { ( "==" | "!=" ) , comparison } ;
comparison         = additive , { ( "<" | "<=" | ">" | ">=" ) , additive } ;
additive           = multiplicative , { ( "+" | "-" ) , multiplicative } ;
multiplicative     = power , { ( "*" | "/" | "%" | "@" ) , power } ;
power              = unary , [ "**" , power ] ;
unary              = ( "-" | "+" ) , unary | postfix ;
postfix            = primary , { call_suffix | member_suffix | index_suffix } ;`;

export interface MilestoneItem {
  number: number;
  title: string;
  status: 'Completed' | 'In Progress' | 'Planned';
  modulePath: string;
  summary: string;
}

export const MILESTONE_ROADMAP: MilestoneItem[] = [
  {
    number: 1,
    title: 'Language Specification & EBNF Grammar',
    status: 'Completed',
    modulePath: 'Obstacle/docs/language-spec.md, Obstacle/docs/grammar.ebnf',
    summary: 'Formal lexical structure, indentation stack rules, static type rules, and complete EBNF grammar specification.',
  },
  {
    number: 2,
    title: 'Lexer & Indentation Token Generator',
    status: 'Completed',
    modulePath: 'Obstacle/compiler/lexer/tokens.py, Obstacle/compiler/lexer/lexer.py',
    summary: 'Single-pass scanner with 1-based line/column tracking, bracket-depth newline suppression, and INDENT/DEDENT token emission.',
  },
  {
    number: 3,
    title: 'Parser & Abstract Syntax Tree (AST)',
    status: 'Completed',
    modulePath: 'Obstacle/compiler/parser/ast_nodes.py, Obstacle/compiler/parser/parser.py',
    summary: 'Recursive-descent statement parser and precedence-climbing expression parser generating source-located AST nodes.',
  },
  {
    number: 4,
    title: 'OBIR Virtual Machine Interpreter & Acceptance Programs',
    status: 'Completed',
    modulePath: 'Obstacle/runtime/interpreter.py, Obstacle/tests/test_compiler.py',
    summary: 'Executes generated OBIR instructions directly via register frames, label jump tables, and lexical scopes.',
  },
  {
    number: 5,
    title: 'Static Type System & Semantic Analyzer',
    status: 'Completed',
    modulePath: 'Obstacle/compiler/semantic/analyzer.py',
    summary: 'Hierarchical symbol table validating let vs mut bindings, function return paths, arity/parameter types, and custom structs.',
  },
  {
    number: 6,
    title: 'Standard Library Foundation',
    status: 'In Progress',
    modulePath: 'Obstacle/runtime/interpreter.py',
    summary: 'Core built-in functions (print, range, len, str, int, float, abs, min, max, sum) implemented; I/O and HTTP modules planned.',
  },
  {
    number: 7,
    title: 'OBIR (Intermediate Representation)',
    status: 'Completed',
    modulePath: 'Obstacle/compiler/ir/obir.py',
    summary: 'Typed 3-address basic-block IR lowering declarations, control-flow jumps, short-circuit logic, and tensor operations.',
  },
  {
    number: 8,
    title: 'LLVM Native Compiler Backend',
    status: 'Planned',
    modulePath: 'Planned (Generation 2)',
    summary: 'Translation of typed OBIR basic blocks into LLVM IR for native machine code generation.',
  },
  {
    number: 9,
    title: 'Tensor Engine (OBSTACLE Intelligence)',
    status: 'In Progress',
    modulePath: 'Obstacle/runtime/interpreter.py (ObstacleTensor)',
    summary: 'First-class Tensor type supporting elementwise arithmetic (+, -, *, /) and dot-product contraction (@).',
  },
  {
    number: 10,
    title: 'Automatic Differentiation Engine',
    status: 'Planned',
    modulePath: 'Planned (Generation 2)',
    summary: 'Reverse-mode computation graph and `grad` operator over OBIR tensor instructions.',
  },
  {
    number: 11,
    title: 'Neural Engine & Layers',
    status: 'Planned',
    modulePath: 'Planned (Generation 2)',
    summary: 'Dense, convolution, normalization, and multi-head attention building blocks.',
  },
  {
    number: 12,
    title: 'Advanced AI & Agent Framework',
    status: 'Planned',
    modulePath: 'Planned (Generation 3)',
    summary: 'Multimodal representations, vector memory indexing, and structured tool-calling agents.',
  },
  {
    number: 13,
    title: 'Rust & C++ Performance Runtime',
    status: 'Planned',
    modulePath: 'Planned (Generation 2/3)',
    summary: 'Migration of performance-critical tensor kernels and memory allocator to C++/Rust.',
  },
  {
    number: 14,
    title: 'CLI (`obs`) & Connected Developer Workbench',
    status: 'Completed',
    modulePath: 'Obstacle/cli/obs.py, server.ts, src/App.tsx',
    summary: '`obs run`, `obs check`, `obs build`, `obs inspect`, `obs test`, and full-stack Python-connected compiler workbench.',
  },
];
