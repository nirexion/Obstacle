export enum TokenType {
  NEWLINE = 'NEWLINE',
  INDENT = 'INDENT',
  DEDENT = 'DEDENT',
  EOF = 'EOF',

  IDENTIFIER = 'IDENTIFIER',
  TYPE_IDENTIFIER = 'TYPE_IDENTIFIER',
  INT_LITERAL = 'INT_LITERAL',
  FLOAT_LITERAL = 'FLOAT_LITERAL',
  STRING_LITERAL = 'STRING_LITERAL',
  BOOL_LITERAL = 'BOOL_LITERAL',

  MODULE = 'MODULE',
  IMPORT = 'IMPORT',
  FN = 'FN',
  ACTION = 'ACTION',
  LET = 'LET',
  MUT = 'MUT',
  STORE = 'STORE',
  CHANGE = 'CHANGE',
  SEAL = 'SEAL',
  TYPE = 'TYPE',
  STRUCT = 'STRUCT',
  DATA = 'DATA',
  ENUM = 'ENUM',
  TRAIT = 'TRAIT',
  IF = 'IF',
  ELIF = 'ELIF',
  ELSE = 'ELSE',
  WHEN = 'WHEN',
  OTHERWISE = 'OTHERWISE',
  FOR = 'FOR',
  IN = 'IN',
  WHILE = 'WHILE',
  LOOP = 'LOOP',
  RETURN = 'RETURN',
  BREAK = 'BREAK',
  CONTINUE = 'CONTINUE',
  MATCH = 'MATCH',
  ATTEMPT = 'ATTEMPT',
  RESCUE = 'RESCUE',
  ENSURE = 'ENSURE',
  RAISE = 'RAISE',
  AS = 'AS',

  AND = 'AND',
  OR = 'OR',
  NOT = 'NOT',
  ASYNC = 'ASYNC',
  AWAIT = 'AWAIT',
  TENSOR = 'TENSOR',
  GRAD = 'GRAD',

  PLUS = 'PLUS',
  MINUS = 'MINUS',
  STAR = 'STAR',
  SLASH = 'SLASH',
  PERCENT = 'PERCENT',
  POWER = 'POWER',
  AT = 'AT',

  EQ = 'EQ',
  NEQ = 'NEQ',
  LT = 'LT',
  LTE = 'LTE',
  GT = 'GT',
  GTE = 'GTE',

  ASSIGN = 'ASSIGN',
  PLUS_ASSIGN = 'PLUS_ASSIGN',
  MINUS_ASSIGN = 'MINUS_ASSIGN',
  STAR_ASSIGN = 'STAR_ASSIGN',
  SLASH_ASSIGN = 'SLASH_ASSIGN',
  ARROW = 'ARROW',
  FAT_ARROW = 'FAT_ARROW',
  DOT_DOT = 'DOT_DOT',
  DOT_DOT_EQ = 'DOT_DOT_EQ',
  QUESTION = 'QUESTION',

  COLON = 'COLON',
  COMMA = 'COMMA',
  DOT = 'DOT',
  LPAREN = 'LPAREN',
  RPAREN = 'RPAREN',
  LBRACKET = 'LBRACKET',
  RBRACKET = 'RBRACKET',
  LBRACE = 'LBRACE',
  RBRACE = 'RBRACE',
}

export interface Token {
  type: TokenType;
  lexeme: string;
  literal: unknown;
  line: number;
  column: number;
}

export interface Diagnostic {
  stage: 'Lex' | 'Parse' | 'Semantic' | 'Runtime';
  message: string;
  line: number;
  column: number;
  source_line?: string;
  filename: string;
  formatted: string;
  code?: string;
  suggestion?: string;
}

export interface ASTNodeDict {
  kind: string;
  line: number;
  column: number;
  [key: string]: unknown;
}

export interface SymbolInfo {
  name: string;
  kind: 'variable' | 'parameter' | 'function' | 'type' | 'builtin';
  type: string;
  mutable: boolean;
  scope: string;
  line: number;
  column: number;
  param_types: string[];
  fields: Record<string, string>;
}

export interface OBIRInstruction {
  opcode: string;
  dest: string | null;
  operands: string[];
  type_tag: string;
  formatted: string;
}

export interface OBIRModule {
  name: string;
  instructions: OBIRInstruction[];
  text: string;
}

export interface EngineRuntimeStateSnapshot {
  worlds: Record<string, Record<string, unknown>>;
  agents: Record<string, Record<string, unknown>>;
  npcs: Record<string, Record<string, unknown>>;
  ecs_entities: Array<{
    id: number;
    name: string;
    tag: string;
    position: [number, number, number];
    velocity: [number, number, number];
    components: Record<string, Record<string, unknown>>;
  }>;
  scenes: Record<
    string,
    {
      name: string;
      nodes: Array<{
        id: string;
        name: string;
        kind: string;
        translation: [number, number, number];
      }>;
    }
  >;
  simulation_ticks: number;
  simulation_time_sec: number;
  deterministic_checksum: string;
  permission_audit_log: Array<{
    tick: number;
    subject: string;
    action: string;
    allowed: boolean;
    reason: string;
  }>;
}

export interface ExecutionResult {
  stdout: string[];
  output_text: string;
  return_value: string;
  globals: Record<string, string>;
  step_count: number;
  engine_state?: EngineRuntimeStateSnapshot;
}

export interface CompilationReport {
  success: boolean;
  filename: string;
  engine: 'python-native' | 'typescript-isomorphic';
  tokens: Token[];
  ast: ASTNodeDict | null;
  symbols: SymbolInfo[];
  obir: OBIRModule | null;
  execution: ExecutionResult | null;
  diagnostics: Diagnostic[];
  durationMs: number;
}

export interface ExampleProgram {
  id: string;
  filename: string;
  title: string;
  category:
    | 'AGI & Game Engine'
    | 'Acceptance'
    | 'Tutorial'
    | 'General Computing'
    | 'AI & Tensors'
    | 'Diagnostics';
  description: string;
  expectedOutput: string;
  source: string;
}

export interface AutomatedTestCaseResult {
  id: string;
  suite:
    | 'Lexer (Milestone 2)'
    | 'Parser & AST (Milestone 3)'
    | 'Static Type System (Milestone 5)'
    | 'Interpreter & Acceptance (Milestone 4)'
    | 'Generation 1 AGI & Game Engine'
    | 'Generation 2 Universal Language';
  name: string;
  passed: boolean;
  assertionSummary: string;
  actualOutput: string;
  durationMs: number;
}
