import { ExampleProgram } from './types';

export const EXAMPLE_PROGRAMS: ExampleProgram[] = [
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
    id: 'acceptance-sum',
    filename: 'acceptance_sum.obs',
    title: 'Initial Acceptance — Integer Arithmetic',
    category: 'Acceptance',
    description: 'Milestone 11 initial acceptance test verifying static Int bindings and arithmetic evaluation.',
    expectedOutput: '30',
    source: `let x: Int = 10
let y: Int = 20

print(x + y)
`,
  },
  {
    id: 'factorial',
    filename: 'factorial.obs',
    title: 'Recursive Factorial (factorial(5) = 120)',
    category: 'Acceptance',
    description: 'Milestone 11 recursive function acceptance program with conditional branching and activation stack frames.',
    expectedOutput: '120',
    source: `fn factorial(n: Int) -> Int:
    if n <= 1:
        return 1

    return n * factorial(n - 1)

print(factorial(5))
`,
  },
  {
    id: 'loops',
    filename: 'loops.obs',
    title: 'Range Iteration Loop (0..4)',
    category: 'Acceptance',
    description: 'Milestone 11 loop acceptance program iterating over range(5).',
    expectedOutput: '0\n1\n2\n3\n4',
    source: `for i in range(5):
    print(i)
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
    expectedOutput: 'Activated layer: Tensor([2.5, 6.5, 12.5])\nDot contraction: 14',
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
    id: 'diag-immutability',
    filename: 'err_immutability.obs',
    title: 'Diagnostic Check — Immutable Reassignment Error',
    category: 'Diagnostics',
    description: 'Demonstrates compile-time SemanticError when attempting to mutate a variable declared with `let` instead of `mut`.',
    expectedOutput: '[SemanticError] Cannot assign to immutable binding',
    source: `let locked_score: Int = 100
# Attempting to reassign an immutable 'let' binding triggers a static SemanticError:
locked_score = locked_score + 50
print(locked_score)
`,
  },
  {
    id: 'diag-type-mismatch',
    filename: 'err_type_mismatch.obs',
    title: 'Diagnostic Check — Static Type Mismatch',
    category: 'Diagnostics',
    description: 'Demonstrates static type validation catching incompatible assignment between String and Int.',
    expectedOutput: '[SemanticError] Type mismatch in declaration',
    source: `fn calculate(a: Int, b: Int) -> Int:
    return a + b

# Passing a String literal to an Int binding is caught before execution:
let invalid_age: Int = "nineteen"
print(calculate(invalid_age, 10))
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
    title: 'Interpreter & Acceptance Programs',
    status: 'Completed',
    modulePath: 'Obstacle/runtime/interpreter.py, Obstacle/tests/test_compiler.py',
    summary: 'Lexically scoped runtime environment executing hello.obs, sum acceptance (30), recursive factorial(5) (120), and range loops.',
  },
  {
    number: 5,
    title: 'Static Type System & Semantic Analyzer',
    status: 'Completed',
    modulePath: 'Obstacle/compiler/semantic/analyzer.py',
    summary: 'Hierarchical symbol table validating let vs mut bindings, function arity/parameter types, return types, and custom structs.',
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
    summary: 'Typed 3-address SSA-style intermediate representation lowering declarations, control-flow blocks, and tensor operations.',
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
    title: 'CLI (`obs`) & Developer Workbench',
    status: 'In Progress',
    modulePath: 'Obstacle/cli/obs.py, src/App.tsx',
    summary: '`obs run`, `obs inspect`, `obs test`, and interactive compiler pipeline inspector operational.',
  },
];
