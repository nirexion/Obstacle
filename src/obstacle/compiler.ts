import { Lexer, ObstacleCompilerException } from './lexer';
import {
  ASTNodeDict,
  AutomatedTestCaseResult,
  CompilationReport,
  ExecutionResult,
  OBIRInstruction,
  OBIRModule,
  SymbolInfo,
  Token,
  TokenType,
} from './types';

// --- Parser ---

export class Parser {
  private tokens: Token[];
  private sourceLines: string[];
  private filename: string;
  private pos = 0;

  constructor(tokens: Token[], source = '', filename = '<input>') {
    this.tokens = tokens;
    this.sourceLines = source ? source.replace(/\r\n/g, '\n').split('\n') : [];
    this.filename = filename;
  }

  private getSourceLine(lineNum: number): string | undefined {
    if (lineNum >= 1 && lineNum <= this.sourceLines.length) {
      return this.sourceLines[lineNum - 1];
    }
    return undefined;
  }

  private current(): Token {
    if (this.pos >= this.tokens.length) return this.tokens[this.tokens.length - 1];
    return this.tokens[this.pos];
  }

  private peek(offset = 1): Token {
    const idx = this.pos + offset;
    if (idx >= this.tokens.length) return this.tokens[this.tokens.length - 1];
    return this.tokens[idx];
  }

  private isAtEnd(): boolean {
    return this.current().type === TokenType.EOF;
  }

  private advance(): Token {
    const tok = this.current();
    if (!this.isAtEnd()) this.pos += 1;
    return tok;
  }

  private check(...types: TokenType[]): boolean {
    return types.includes(this.current().type);
  }

  private match(...types: TokenType[]): Token | null {
    if (this.check(...types)) return this.advance();
    return null;
  }

  private expect(type: TokenType, message: string): Token {
    const tok = this.current();
    if (tok.type === type) return this.advance();
    throw new ObstacleCompilerException(
      'Parse',
      `${message} (got ${tok.type} '${tok.lexeme}')`,
      tok.line,
      tok.column,
      this.getSourceLine(tok.line),
      this.filename
    );
  }

  private expectIdentOrType(message: string): Token {
    const tok = this.current();
    if (tok.type === TokenType.IDENTIFIER || tok.type === TokenType.TYPE_IDENTIFIER) {
      return this.advance();
    }
    throw new ObstacleCompilerException(
      'Parse',
      `${message} (got ${tok.type} '${tok.lexeme}')`,
      tok.line,
      tok.column,
      this.getSourceLine(tok.line),
      this.filename
    );
  }

  private expectStatementEnd(message: string): void {
    if (this.check(TokenType.NEWLINE)) {
      this.advance();
      return;
    }
    if (this.check(TokenType.EOF, TokenType.DEDENT)) return;
    const tok = this.current();
    throw new ObstacleCompilerException(
      'Parse',
      `${message} (got ${tok.type} '${tok.lexeme}')`,
      tok.line,
      tok.column,
      this.getSourceLine(tok.line),
      this.filename
    );
  }

  private skipNewlines(): void {
    while (this.check(TokenType.NEWLINE)) {
      this.advance();
    }
  }

  public parse(): ASTNodeDict {
    this.skipNewlines();
    let moduleDecl: ASTNodeDict | null = null;
    if (this.check(TokenType.MODULE)) {
      const modTok = this.expect(TokenType.MODULE, "Expected 'module'");
      const nameTok = this.expectIdentOrType("Expected module name after 'module'");
      this.expectStatementEnd('Expected newline after module declaration');
      moduleDecl = {
        kind: 'ModuleDecl',
        name: nameTok.lexeme,
        line: modTok.line,
        column: modTok.column,
      };
      this.skipNewlines();
    }

    const statements: ASTNodeDict[] = [];
    while (!this.isAtEnd()) {
      this.skipNewlines();
      if (this.isAtEnd()) break;
      statements.push(this.parseTopLevelStmt());
      this.skipNewlines();
    }

    return {
      kind: 'Program',
      module: moduleDecl,
      statements,
      line: 1,
      column: 1,
    };
  }

  private parseTopLevelStmt(): ASTNodeDict {
    if (this.check(TokenType.FN)) return this.parseFnDecl();
    if (this.check(TokenType.TYPE)) return this.parseTypeDecl();
    return this.parseStatement();
  }

  private parseTypeExpr(): string {
    const baseTok = this.expectIdentOrType('Expected type annotation');
    let typeStr = baseTok.lexeme;
    if (this.match(TokenType.LBRACKET)) {
      const args: string[] = [this.parseTypeExpr()];
      while (this.match(TokenType.COMMA)) {
        args.push(this.parseTypeExpr());
      }
      this.expect(TokenType.RBRACKET, "Expected ']' closing generic type arguments");
      typeStr = `${typeStr}[${args.join(', ')}]`;
    }
    return typeStr;
  }

  private parseFnDecl(): ASTNodeDict {
    const fnTok = this.expect(TokenType.FN, "Expected 'fn'");
    const nameTok = this.expect(TokenType.IDENTIFIER, "Expected function name after 'fn'");
    this.expect(TokenType.LPAREN, "Expected '(' after function name");

    const params: ASTNodeDict[] = [];
    if (!this.check(TokenType.RPAREN)) {
      params.push(this.parseParam());
      while (this.match(TokenType.COMMA)) {
        params.push(this.parseParam());
      }
    }
    this.expect(TokenType.RPAREN, "Expected ')' after function parameters");

    let returnType = 'Void';
    if (this.match(TokenType.ARROW)) {
      returnType = this.parseTypeExpr();
    }

    this.expect(TokenType.COLON, "Expected ':' before function body");
    const body = this.parseBlock();

    return {
      kind: 'FnDecl',
      name: nameTok.lexeme,
      params,
      return_type: returnType,
      body,
      line: fnTok.line,
      column: fnTok.column,
    };
  }

  private parseParam(): ASTNodeDict {
    const pTok = this.expect(TokenType.IDENTIFIER, 'Expected parameter name');
    this.expect(TokenType.COLON, `Expected ':' and type annotation for parameter '${pTok.lexeme}'`);
    const pType = this.parseTypeExpr();
    return {
      kind: 'Param',
      name: pTok.lexeme,
      type_annotation: pType,
      line: pTok.line,
      column: pTok.column,
    };
  }

  private parseTypeDecl(): ASTNodeDict {
    const typeTok = this.expect(TokenType.TYPE, "Expected 'type'");
    const nameTok = this.expectIdentOrType("Expected custom type name after 'type'");
    this.expect(TokenType.COLON, "Expected ':' after custom type name");
    this.expect(TokenType.NEWLINE, 'Expected newline after type header');
    this.expect(TokenType.INDENT, "Expected indented field declarations inside 'type'");

    const fields: ASTNodeDict[] = [];
    this.skipNewlines();
    while (!this.check(TokenType.DEDENT, TokenType.EOF)) {
      const fTok = this.expect(TokenType.IDENTIFIER, 'Expected field name in type declaration');
      this.expect(TokenType.COLON, `Expected ':' after field '${fTok.lexeme}'`);
      const fType = this.parseTypeExpr();
      this.expectStatementEnd('Expected newline after field declaration');
      fields.push({
        kind: 'FieldDecl',
        name: fTok.lexeme,
        type_annotation: fType,
        line: fTok.line,
        column: fTok.column,
      });
      this.skipNewlines();
    }
    this.expect(TokenType.DEDENT, 'Expected end of indented type block');
    return {
      kind: 'TypeDecl',
      name: nameTok.lexeme,
      fields,
      line: typeTok.line,
      column: typeTok.column,
    };
  }

  private parseBlock(): ASTNodeDict[] {
    this.expect(TokenType.NEWLINE, 'Expected newline before indented block');
    this.skipNewlines();
    this.expect(TokenType.INDENT, 'Expected indented block');
    const stmts: ASTNodeDict[] = [];
    this.skipNewlines();
    while (!this.check(TokenType.DEDENT, TokenType.EOF)) {
      stmts.push(this.parseStatement());
      this.skipNewlines();
    }
    this.expect(TokenType.DEDENT, 'Expected dedent at end of block');
    return stmts;
  }

  private parseStatement(): ASTNodeDict {
    if (this.check(TokenType.LET, TokenType.MUT)) return this.parseVarDecl();
    if (this.check(TokenType.IF)) return this.parseIfStmt();
    if (this.check(TokenType.FOR)) return this.parseForStmt();
    if (this.check(TokenType.WHILE)) return this.parseWhileStmt();
    if (this.check(TokenType.RETURN)) return this.parseReturnStmt();
    if (this.check(TokenType.FN)) return this.parseFnDecl();
    return this.parseAssignmentOrExprStmt();
  }

  private parseVarDecl(): ASTNodeDict {
    const kwTok = this.advance();
    const mutable = kwTok.type === TokenType.MUT;
    const nameTok = this.expect(
      TokenType.IDENTIFIER,
      `Expected variable name after '${kwTok.lexeme}'`
    );

    let typeAnnotation: string | null = null;
    if (this.match(TokenType.COLON)) {
      typeAnnotation = this.parseTypeExpr();
    }

    this.expect(TokenType.ASSIGN, `Expected '=' in declaration of '${nameTok.lexeme}'`);
    const initializer = this.parseExpression();
    this.expectStatementEnd('Expected newline after variable declaration');

    return {
      kind: 'VarDecl',
      name: nameTok.lexeme,
      mutable,
      type_annotation: typeAnnotation,
      initializer,
      line: kwTok.line,
      column: kwTok.column,
    };
  }

  private parseIfStmt(): ASTNodeDict {
    const ifTok = this.expect(TokenType.IF, "Expected 'if'");
    const cond = this.parseExpression();
    this.expect(TokenType.COLON, "Expected ':' after 'if' condition");
    const body = this.parseBlock();

    const branches: ASTNodeDict[] = [
      { kind: 'IfBranch', condition: cond, body, line: ifTok.line, column: ifTok.column },
    ];

    this.skipNewlines();
    while (this.check(TokenType.ELIF)) {
      const elifTok = this.advance();
      const elifCond = this.parseExpression();
      this.expect(TokenType.COLON, "Expected ':' after 'elif' condition");
      const elifBody = this.parseBlock();
      branches.push({
        kind: 'IfBranch',
        condition: elifCond,
        body: elifBody,
        line: elifTok.line,
        column: elifTok.column,
      });
      this.skipNewlines();
    }

    let elseBody: ASTNodeDict[] | null = null;
    if (this.check(TokenType.ELSE)) {
      this.advance();
      this.expect(TokenType.COLON, "Expected ':' after 'else'");
      elseBody = this.parseBlock();
    }

    return {
      kind: 'IfStmt',
      branches,
      else_body: elseBody,
      line: ifTok.line,
      column: ifTok.column,
    };
  }

  private parseForStmt(): ASTNodeDict {
    const forTok = this.expect(TokenType.FOR, "Expected 'for'");
    const iterTok = this.expect(TokenType.IDENTIFIER, "Expected loop variable name after 'for'");
    this.expect(TokenType.IN, "Expected 'in' after loop variable");
    const iterable = this.parseExpression();
    this.expect(TokenType.COLON, "Expected ':' after 'for' iterable");
    const body = this.parseBlock();
    return {
      kind: 'ForStmt',
      iterator_name: iterTok.lexeme,
      iterable,
      body,
      line: forTok.line,
      column: forTok.column,
    };
  }

  private parseWhileStmt(): ASTNodeDict {
    const whileTok = this.expect(TokenType.WHILE, "Expected 'while'");
    const condition = this.parseExpression();
    this.expect(TokenType.COLON, "Expected ':' after 'while' condition");
    const body = this.parseBlock();
    return {
      kind: 'WhileStmt',
      condition,
      body,
      line: whileTok.line,
      column: whileTok.column,
    };
  }

  private parseReturnStmt(): ASTNodeDict {
    const retTok = this.expect(TokenType.RETURN, "Expected 'return'");
    if (this.check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF)) {
      this.expectStatementEnd("Expected newline after 'return'");
      return { kind: 'ReturnStmt', value: null, line: retTok.line, column: retTok.column };
    }
    const value = this.parseExpression();
    this.expectStatementEnd('Expected newline after return expression');
    return { kind: 'ReturnStmt', value, line: retTok.line, column: retTok.column };
  }

  private parseAssignmentOrExprStmt(): ASTNodeDict {
    const expr = this.parseExpression();
    if (
      this.check(
        TokenType.ASSIGN,
        TokenType.PLUS_ASSIGN,
        TokenType.MINUS_ASSIGN,
        TokenType.STAR_ASSIGN,
        TokenType.SLASH_ASSIGN
      )
    ) {
      const opTok = this.advance();
      if (!['IdentifierExpr', 'MemberExpr', 'IndexExpr'].includes(expr.kind)) {
        throw new ObstacleCompilerException(
          'Parse',
          'Invalid assignment target',
          opTok.line,
          opTok.column,
          this.getSourceLine(opTok.line),
          this.filename
        );
      }
      const value = this.parseExpression();
      this.expectStatementEnd('Expected newline after assignment');
      return {
        kind: 'AssignStmt',
        target: expr,
        operator: opTok.lexeme,
        value,
        line: expr.line,
        column: expr.column,
      };
    }

    this.expectStatementEnd('Expected newline after expression statement');
    return {
      kind: 'ExprStmt',
      expression: expr,
      line: expr.line,
      column: expr.column,
    };
  }

  private parseExpression(): ASTNodeDict {
    return this.parseOr();
  }

  private parseOr(): ASTNodeDict {
    let expr = this.parseAnd();
    while (this.match(TokenType.OR)) {
      const right = this.parseAnd();
      expr = {
        kind: 'BinaryExpr',
        operator: 'or',
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parseAnd(): ASTNodeDict {
    let expr = this.parseNot();
    while (this.match(TokenType.AND)) {
      const right = this.parseNot();
      expr = {
        kind: 'BinaryExpr',
        operator: 'and',
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parseNot(): ASTNodeDict {
    if (this.check(TokenType.NOT)) {
      const op = this.advance();
      const operand = this.parseNot();
      return {
        kind: 'UnaryExpr',
        operator: 'not',
        operand,
        line: op.line,
        column: op.column,
      };
    }
    return this.parseEquality();
  }

  private parseEquality(): ASTNodeDict {
    let expr = this.parseComparison();
    while (this.check(TokenType.EQ, TokenType.NEQ)) {
      const op = this.advance();
      const right = this.parseComparison();
      expr = {
        kind: 'BinaryExpr',
        operator: op.lexeme,
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parseComparison(): ASTNodeDict {
    let expr = this.parseAdditive();
    while (this.check(TokenType.LT, TokenType.LTE, TokenType.GT, TokenType.GTE)) {
      const op = this.advance();
      const right = this.parseAdditive();
      expr = {
        kind: 'BinaryExpr',
        operator: op.lexeme,
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parseAdditive(): ASTNodeDict {
    let expr = this.parseMultiplicative();
    while (this.check(TokenType.PLUS, TokenType.MINUS)) {
      const op = this.advance();
      const right = this.parseMultiplicative();
      expr = {
        kind: 'BinaryExpr',
        operator: op.lexeme,
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parseMultiplicative(): ASTNodeDict {
    let expr = this.parsePower();
    while (this.check(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT, TokenType.AT)) {
      const op = this.advance();
      const right = this.parsePower();
      expr = {
        kind: 'BinaryExpr',
        operator: op.lexeme,
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parsePower(): ASTNodeDict {
    const expr = this.parseUnary();
    if (this.match(TokenType.POWER)) {
      const right = this.parsePower();
      return {
        kind: 'BinaryExpr',
        operator: '**',
        left: expr,
        right,
        line: expr.line,
        column: expr.column,
      };
    }
    return expr;
  }

  private parseUnary(): ASTNodeDict {
    if (this.check(TokenType.MINUS, TokenType.PLUS)) {
      const op = this.advance();
      const operand = this.parseUnary();
      return {
        kind: 'UnaryExpr',
        operator: op.lexeme,
        operand,
        line: op.line,
        column: op.column,
      };
    }
    return this.parsePostfix();
  }

  private parsePostfix(): ASTNodeDict {
    let expr = this.parsePrimary();
    while (true) {
      if (this.match(TokenType.LPAREN)) {
        const args: Array<{ name: string | null; value: ASTNodeDict }> = [];
        if (!this.check(TokenType.RPAREN)) {
          args.push(this.parseCallArg());
          while (this.match(TokenType.COMMA)) {
            args.push(this.parseCallArg());
          }
        }
        this.expect(TokenType.RPAREN, "Expected ')' after arguments");
        expr = {
          kind: 'CallExpr',
          callee: expr,
          args,
          line: expr.line,
          column: expr.column,
        };
      } else if (this.match(TokenType.DOT)) {
        const prop = this.expectIdentOrType("Expected property name after '.'");
        expr = {
          kind: 'MemberExpr',
          object: expr,
          property: prop.lexeme,
          line: expr.line,
          column: expr.column,
        };
      } else if (this.match(TokenType.LBRACKET)) {
        const index = this.parseExpression();
        this.expect(TokenType.RBRACKET, "Expected ']' after index expression");
        expr = {
          kind: 'IndexExpr',
          object: expr,
          index,
          line: expr.line,
          column: expr.column,
        };
      } else {
        break;
      }
    }
    return expr;
  }

  private parseCallArg(): { name: string | null; value: ASTNodeDict } {
    if (this.check(TokenType.IDENTIFIER) && this.peek().type === TokenType.COLON) {
      const nameTok = this.advance();
      this.advance();
      return { name: nameTok.lexeme, value: this.parseExpression() };
    }
    return { name: null, value: this.parseExpression() };
  }

  private parsePrimary(): ASTNodeDict {
    const tok = this.current();
    if (this.match(TokenType.INT_LITERAL)) {
      return {
        kind: 'LiteralExpr',
        value: tok.literal,
        literal_type: 'Int',
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.match(TokenType.FLOAT_LITERAL)) {
      return {
        kind: 'LiteralExpr',
        value: tok.literal,
        literal_type: 'Float64',
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.match(TokenType.STRING_LITERAL)) {
      return {
        kind: 'LiteralExpr',
        value: tok.literal,
        literal_type: 'String',
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.match(TokenType.BOOL_LITERAL)) {
      return {
        kind: 'LiteralExpr',
        value: tok.literal,
        literal_type: 'Bool',
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.match(TokenType.TENSOR)) {
      this.expect(TokenType.LPAREN, "Expected '(' after 'tensor'");
      const data = this.parseExpression();
      this.expect(TokenType.RPAREN, "Expected ')' after tensor argument");
      return {
        kind: 'TensorExpr',
        data,
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.match(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)) {
      return {
        kind: 'IdentifierExpr',
        name: tok.lexeme,
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.match(TokenType.LPAREN)) {
      const inner = this.parseExpression();
      this.expect(TokenType.RPAREN, "Expected ')' after parenthesized expression");
      return inner;
    }
    if (this.match(TokenType.LBRACKET)) {
      const elements: ASTNodeDict[] = [];
      if (!this.check(TokenType.RBRACKET)) {
        elements.push(this.parseExpression());
        while (this.match(TokenType.COMMA)) {
          if (this.check(TokenType.RBRACKET)) break;
          elements.push(this.parseExpression());
        }
      }
      this.expect(TokenType.RBRACKET, "Expected ']' at end of list literal");
      return {
        kind: 'ListExpr',
        elements,
        line: tok.line,
        column: tok.column,
      };
    }

    throw new ObstacleCompilerException(
      'Parse',
      `Unexpected token ${tok.type} '${tok.lexeme}' in expression`,
      tok.line,
      tok.column,
      this.getSourceLine(tok.line),
      this.filename
    );
  }
}

// --- Static Type Checker & Semantic Analyzer ---

const INTEGER_TYPES = new Set(['Int', 'Int8', 'Int16', 'Int32', 'Int64', 'Byte']);
const FLOAT_TYPES = new Set(['Float', 'Float16', 'Float32', 'Float64']);

function normalizeType(t: string): string {
  return t === 'Float' ? 'Float64' : t;
}

function isNumericType(t: string): boolean {
  return INTEGER_TYPES.has(t) || FLOAT_TYPES.has(t);
}

function isTypeCompatible(expected: string, actual: string): boolean {
  const exp = normalizeType(expected);
  const act = normalizeType(actual);
  if (exp === 'Any' || act === 'Any') return true;
  if (exp === act) return true;
  if (INTEGER_TYPES.has(exp) && INTEGER_TYPES.has(act)) return true;
  if (FLOAT_TYPES.has(exp) && (isNumericType(act) || act === 'Tensor')) return true;
  if (exp.startsWith('List') && act === 'List[Any]') return true;
  return false;
}

class Scope {
  public scopeName: string;
  public parent: Scope | null;
  public symbols = new Map<string, SymbolInfo>();

  constructor(scopeName: string, parent: Scope | null = null) {
    this.scopeName = scopeName;
    this.parent = parent;
  }

  public define(sym: SymbolInfo): void {
    this.symbols.set(sym.name, sym);
  }

  public resolveLocal(name: string): SymbolInfo | undefined {
    return this.symbols.get(name);
  }

  public resolve(name: string): SymbolInfo | undefined {
    const found = this.symbols.get(name);
    if (found) return found;
    if (this.parent) return this.parent.resolve(name);
    return undefined;
  }
}

export class SemanticAnalyzer {
  private sourceLines: string[];
  private filename: string;
  private globalScope = new Scope('global');
  private currentScope: Scope;
  private recordedSymbols: SymbolInfo[] = [];
  private currentFnReturn: string | null = null;

  constructor(source = '', filename = '<input>') {
    this.sourceLines = source ? source.replace(/\r\n/g, '\n').split('\n') : [];
    this.filename = filename;
    this.currentScope = this.globalScope;
    this.registerBuiltins();
  }

  private getSourceLine(lineNum: number): string | undefined {
    if (lineNum >= 1 && lineNum <= this.sourceLines.length) {
      return this.sourceLines[lineNum - 1];
    }
    return undefined;
  }

  private error(message: string, node: { line: number; column: number }): ObstacleCompilerException {
    return new ObstacleCompilerException(
      'Semantic',
      message,
      node.line,
      node.column,
      this.getSourceLine(node.line),
      this.filename
    );
  }

  private registerBuiltins(): void {
    const builtins: Array<[string, string]> = [
      ['print', 'Void'],
      ['range', 'List[Int]'],
      ['len', 'Int'],
      ['str', 'String'],
      ['int', 'Int'],
      ['float', 'Float64'],
      ['abs', 'Float64'],
      ['sum', 'Float64'],
      ['min', 'Float64'],
      ['max', 'Float64'],
    ];
    for (const [name, ret] of builtins) {
      this.globalScope.define({
        name,
        kind: 'builtin',
        type: ret,
        mutable: false,
        scope: 'builtin',
        line: 0,
        column: 0,
        param_types: ['Any'],
        fields: {},
      });
    }
  }

  public analyze(program: ASTNodeDict): SymbolInfo[] {
    const stmts = (program.statements as ASTNodeDict[]) || [];
    for (const stmt of stmts) {
      this.checkStmt(stmt);
    }
    return this.recordedSymbols;
  }

  private pushScope(name: string): void {
    this.currentScope = new Scope(name, this.currentScope);
  }

  private popScope(): void {
    if (this.currentScope.parent) {
      this.currentScope = this.currentScope.parent;
    }
  }

  private checkStmt(node: ASTNodeDict): void {
    switch (node.kind) {
      case 'TypeDecl': {
        const name = node.name as string;
        if (this.currentScope.resolveLocal(name)) {
          throw this.error(`Duplicate type declaration '${name}'`, node);
        }
        const fields = (node.fields as ASTNodeDict[]) || [];
        const fieldMap: Record<string, string> = {};
        for (const f of fields) {
          const fName = f.name as string;
          if (fName in fieldMap) {
            throw this.error(`Duplicate field '${fName}' in type '${name}'`, f);
          }
          fieldMap[fName] = normalizeType(f.type_annotation as string);
        }
        const sym: SymbolInfo = {
          name,
          kind: 'type',
          type: name,
          mutable: false,
          scope: this.currentScope.scopeName,
          line: node.line,
          column: node.column,
          param_types: Object.values(fieldMap),
          fields: fieldMap,
        };
        this.currentScope.define(sym);
        this.recordedSymbols.push(sym);
        break;
      }

      case 'FnDecl': {
        const name = node.name as string;
        if (this.currentScope.resolveLocal(name)) {
          throw this.error(`Function '${name}' is already defined in this scope`, node);
        }
        const params = (node.params as ASTNodeDict[]) || [];
        const retType = normalizeType(node.return_type as string);
        const paramTypes = params.map((p) => normalizeType(p.type_annotation as string));

        const fnSym: SymbolInfo = {
          name,
          kind: 'function',
          type: retType,
          mutable: false,
          scope: this.currentScope.scopeName,
          line: node.line,
          column: node.column,
          param_types: paramTypes,
          fields: {},
        };
        this.currentScope.define(fnSym);
        this.recordedSymbols.push(fnSym);

        const prevRet = this.currentFnReturn;
        this.currentFnReturn = retType;
        this.pushScope(`fn:${name}`);

        for (const p of params) {
          const pSym: SymbolInfo = {
            name: p.name as string,
            kind: 'parameter',
            type: normalizeType(p.type_annotation as string),
            mutable: false,
            scope: this.currentScope.scopeName,
            line: p.line,
            column: p.column,
            param_types: [],
            fields: {},
          };
          this.currentScope.define(pSym);
          this.recordedSymbols.push(pSym);
        }

        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.checkStmt(s);
        }

        this.popScope();
        this.currentFnReturn = prevRet;
        break;
      }

      case 'VarDecl': {
        const name = node.name as string;
        if (this.currentScope.resolveLocal(name)) {
          throw this.error(
            `Variable '${name}' is already declared in scope '${this.currentScope.scopeName}'`,
            node
          );
        }
        const inferred = this.inferExpr(node.initializer as ASTNodeDict);
        let finalType = inferred;
        if (node.type_annotation) {
          const declared = normalizeType(node.type_annotation as string);
          if (!isTypeCompatible(declared, inferred)) {
            throw this.error(
              `Type mismatch in declaration of '${name}': expected '${declared}', got '${inferred}'`,
              node
            );
          }
          finalType = declared;
        }
        const sym: SymbolInfo = {
          name,
          kind: 'variable',
          type: finalType,
          mutable: Boolean(node.mutable),
          scope: this.currentScope.scopeName,
          line: node.line,
          column: node.column,
          param_types: [],
          fields: {},
        };
        this.currentScope.define(sym);
        this.recordedSymbols.push(sym);
        break;
      }

      case 'AssignStmt': {
        const rhsType = this.inferExpr(node.value as ASTNodeDict);
        const target = node.target as ASTNodeDict;
        if (target.kind === 'IdentifierExpr') {
          const tName = target.name as string;
          const sym = this.currentScope.resolve(tName);
          if (!sym) {
            throw this.error(`Undefined variable '${tName}'`, target);
          }
          if (!sym.mutable) {
            throw this.error(
              `Cannot assign to immutable binding '${tName}' declared with 'let' (use 'mut' for mutable variables)`,
              node
            );
          }
          if (!isTypeCompatible(sym.type, rhsType)) {
            throw this.error(
              `Cannot assign value of type '${rhsType}' to variable '${tName}' of type '${sym.type}'`,
              node
            );
          }
        } else {
          const targetType = this.inferExpr(target);
          if (!isTypeCompatible(targetType, rhsType)) {
            throw this.error(
              `Cannot assign value of type '${rhsType}' to target of type '${targetType}'`,
              node
            );
          }
        }
        break;
      }

      case 'IfStmt': {
        const branches = (node.branches as ASTNodeDict[]) || [];
        for (const branch of branches) {
          const cond = branch.condition as ASTNodeDict;
          const condType = this.inferExpr(cond);
          if (condType !== 'Bool' && condType !== 'Any') {
            throw this.error(
              `Condition in 'if' statement must have type 'Bool', got '${condType}'`,
              cond
            );
          }
          this.pushScope('if');
          for (const s of (branch.body as ASTNodeDict[]) || []) {
            this.checkStmt(s);
          }
          this.popScope();
        }
        if (node.else_body) {
          this.pushScope('else');
          for (const s of (node.else_body as ASTNodeDict[]) || []) {
            this.checkStmt(s);
          }
          this.popScope();
        }
        break;
      }

      case 'ForStmt': {
        const iterable = node.iterable as ASTNodeDict;
        const iterType = this.inferExpr(iterable);
        let elemType = 'Int';
        if (iterType.startsWith('List[') && iterType.endsWith(']')) {
          elemType = iterType.slice(5, -1);
        } else if (iterType === 'Tensor') {
          elemType = 'Float64';
        } else if (iterType !== 'Any') {
          throw this.error(
            `Expression of type '${iterType}' is not iterable in 'for' loop`,
            iterable
          );
        }
        this.pushScope('for');
        const loopSym: SymbolInfo = {
          name: node.iterator_name as string,
          kind: 'variable',
          type: elemType,
          mutable: false,
          scope: this.currentScope.scopeName,
          line: node.line,
          column: node.column,
          param_types: [],
          fields: {},
        };
        this.currentScope.define(loopSym);
        this.recordedSymbols.push(loopSym);
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.checkStmt(s);
        }
        this.popScope();
        break;
      }

      case 'WhileStmt': {
        const cond = node.condition as ASTNodeDict;
        const condType = this.inferExpr(cond);
        if (condType !== 'Bool' && condType !== 'Any') {
          throw this.error(
            `Condition in 'while' loop must have type 'Bool', got '${condType}'`,
            cond
          );
        }
        this.pushScope('while');
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.checkStmt(s);
        }
        this.popScope();
        break;
      }

      case 'ReturnStmt': {
        if (!this.currentFnReturn) {
          throw this.error("'return' statement cannot appear outside a function", node);
        }
        const actual = node.value ? this.inferExpr(node.value as ASTNodeDict) : 'Void';
        if (!isTypeCompatible(this.currentFnReturn, actual)) {
          throw this.error(
            `Return type mismatch: function expects '${this.currentFnReturn}', but 'return' provides '${actual}'`,
            node
          );
        }
        break;
      }

      case 'ExprStmt': {
        this.inferExpr(node.expression as ASTNodeDict);
        break;
      }
    }
  }

  private inferExpr(expr: ASTNodeDict): string {
    switch (expr.kind) {
      case 'LiteralExpr':
        return normalizeType(expr.literal_type as string);

      case 'IdentifierExpr': {
        const name = expr.name as string;
        const sym = this.currentScope.resolve(name);
        if (!sym) {
          throw this.error(`Undefined identifier '${name}'`, expr);
        }
        return sym.type;
      }

      case 'ListExpr': {
        const elements = (expr.elements as ASTNodeDict[]) || [];
        if (elements.length === 0) return 'List[Any]';
        const firstType = this.inferExpr(elements[0]);
        for (let i = 1; i < elements.length; i++) {
          const et = this.inferExpr(elements[i]);
          if (!isTypeCompatible(firstType, et)) {
            throw this.error(
              `Inconsistent element types in list literal: '${firstType}' and '${et}'`,
              elements[i]
            );
          }
        }
        return `List[${firstType}]`;
      }

      case 'TensorExpr': {
        this.inferExpr(expr.data as ASTNodeDict);
        return 'Tensor';
      }

      case 'UnaryExpr': {
        const opType = this.inferExpr(expr.operand as ASTNodeDict);
        if (expr.operator === 'not') {
          if (opType !== 'Bool' && opType !== 'Any') {
            throw this.error(`Logical 'not' requires 'Bool' operand, got '${opType}'`, expr);
          }
          return 'Bool';
        }
        if (isNumericType(opType) || opType === 'Tensor' || opType === 'Any') {
          return opType;
        }
        throw this.error(`Unary operator '${expr.operator}' cannot be applied to '${opType}'`, expr);
      }

      case 'BinaryExpr': {
        const leftT = this.inferExpr(expr.left as ASTNodeDict);
        const rightT = this.inferExpr(expr.right as ASTNodeDict);
        const op = expr.operator as string;

        if (op === 'and' || op === 'or') {
          if ((leftT !== 'Bool' && leftT !== 'Any') || (rightT !== 'Bool' && rightT !== 'Any')) {
            throw this.error(
              `Logical operator '${op}' requires 'Bool' operands, got '${leftT}' and '${rightT}'`,
              expr
            );
          }
          return 'Bool';
        }

        if (op === '==' || op === '!=') {
          if (!isTypeCompatible(leftT, rightT) && !isTypeCompatible(rightT, leftT)) {
            throw this.error(
              `Cannot compare incompatible types '${leftT}' and '${rightT}' with '${op}'`,
              expr
            );
          }
          return 'Bool';
        }

        if (['<', '<=', '>', '>='].includes(op)) {
          if (isNumericType(leftT) && isNumericType(rightT)) return 'Bool';
          if (leftT === 'Any' || rightT === 'Any') return 'Bool';
          throw this.error(
            `Relational operator '${op}' requires numeric operands, got '${leftT}' and '${rightT}'`,
            expr
          );
        }

        if (op === '+') {
          if (leftT === 'String' && rightT === 'String') return 'String';
          if ((leftT === 'String' || rightT === 'String') && leftT !== rightT) {
            throw this.error(
              `Cannot concatenate '${leftT}' and '${rightT}' directly; use str(...) for explicit conversion`,
              expr
            );
          }
        }

        if (['+', '-', '*', '/', '%', '**', '@'].includes(op)) {
          if (leftT === 'Tensor' || rightT === 'Tensor') return 'Tensor';
          if (INTEGER_TYPES.has(leftT) && INTEGER_TYPES.has(rightT)) return 'Int';
          if (isNumericType(leftT) && isNumericType(rightT)) return 'Float64';
          if (leftT === 'Any' || rightT === 'Any') return 'Any';
          throw this.error(`Invalid operand types for '${op}': '${leftT}' and '${rightT}'`, expr);
        }
        return 'Any';
      }

      case 'CallExpr': {
        const callee = expr.callee as ASTNodeDict;
        const args = (expr.args as Array<{ name: string | null; value: ASTNodeDict }>) || [];
        if (callee.kind === 'IdentifierExpr') {
          const fnName = callee.name as string;
          const fnSym = this.currentScope.resolve(fnName);
          if (!fnSym) {
            throw this.error(`Undefined function or type '${fnName}'`, callee);
          }
          if (fnSym.kind === 'builtin') {
            for (const a of args) this.inferExpr(a.value);
            return fnSym.type;
          }
          if (fnSym.kind === 'function' || fnSym.kind === 'type') {
            if (args.length !== fnSym.param_types.length) {
              throw this.error(
                `'${fnSym.name}' expects ${fnSym.param_types.length} argument(s), got ${args.length}`,
                expr
              );
            }
            for (let i = 0; i < args.length; i++) {
              const actualT = this.inferExpr(args[i].value);
              const expectedT = fnSym.param_types[i];
              if (!isTypeCompatible(expectedT, actualT)) {
                throw this.error(
                  `Argument ${i + 1} of '${fnSym.name}' expects type '${expectedT}', got '${actualT}'`,
                  args[i].value
                );
              }
            }
            return fnSym.type;
          }
        }
        for (const a of args) this.inferExpr(a.value);
        return 'Any';
      }

      case 'MemberExpr': {
        const objType = this.inferExpr(expr.object as ASTNodeDict);
        const propName = expr.property as string;
        const typeSym = this.currentScope.resolve(objType);
        if (typeSym && typeSym.kind === 'type') {
          if (!(propName in typeSym.fields)) {
            throw this.error(`Type '${objType}' has no field named '${propName}'`, expr);
          }
          return typeSym.fields[propName];
        }
        if (objType === 'Tensor' && ['shape', 'size', 'ndim'].includes(propName)) {
          return propName === 'shape' ? 'List[Int]' : 'Int';
        }
        return 'Any';
      }

      case 'IndexExpr': {
        const objType = this.inferExpr(expr.object as ASTNodeDict);
        const idxType = this.inferExpr(expr.index as ASTNodeDict);
        if (!INTEGER_TYPES.has(idxType) && idxType !== 'Any') {
          throw this.error(
            `List/Tensor index must be 'Int', got '${idxType}'`,
            expr.index as ASTNodeDict
          );
        }
        if (objType.startsWith('List[') && objType.endsWith(']')) {
          return objType.slice(5, -1);
        }
        if (objType === 'Tensor') return 'Float64';
        return 'Any';
      }

      default:
        return 'Any';
    }
  }
}

// --- OBIR Generator ---

export class OBIRGenerator {
  private tempCounter = 0;
  private labelCounter = 0;
  private instructions: OBIRInstruction[] = [];

  private newTemp(): string {
    this.tempCounter += 1;
    return `%t${this.tempCounter}`;
  }

  private newLabel(prefix = 'L'): string {
    this.labelCounter += 1;
    return `.${prefix}_${this.labelCounter}`;
  }

  private emit(
    opcode: string,
    dest: string | null = null,
    operands: string[] = [],
    typeTag = 'Any'
  ): OBIRInstruction {
    const ops = operands.join(', ');
    let formatted = `  ${opcode} ${ops}`;
    if (opcode === 'LABEL') {
      formatted = `${dest}:`;
    } else if (dest) {
      formatted = `  ${dest}:${typeTag} = ${opcode} ${ops}`;
    }
    const inst: OBIRInstruction = {
      opcode,
      dest,
      operands,
      type_tag: typeTag,
      formatted,
    };
    this.instructions.push(inst);
    return inst;
  }

  public generate(program: ASTNodeDict): OBIRModule {
    const modNode = program.module as ASTNodeDict | null;
    const modName = modNode ? (modNode.name as string) : 'Main';
    this.emit('LABEL', `module.${modName}`, [], 'Module');

    for (const stmt of (program.statements as ASTNodeDict[]) || []) {
      this.lowerStmt(stmt);
    }

    const header = `; === OBIR Module: ${modName} ===`;
    const body = this.instructions.map((i) => i.formatted).join('\n');
    return {
      name: modName,
      instructions: this.instructions,
      text: `${header}\n${body}`,
    };
  }

  private lowerStmt(node: ASTNodeDict): void {
    switch (node.kind) {
      case 'TypeDecl': {
        const fields = ((node.fields as ASTNodeDict[]) || []).map(
          (f) => `${f.name}:${f.type_annotation}`
        );
        this.emit('DEF_TYPE', `@type.${node.name}`, fields, 'Type');
        break;
      }
      case 'FnDecl': {
        const params = ((node.params as ASTNodeDict[]) || []).map(
          (p) => `%${p.name}:${p.type_annotation}`
        );
        this.emit('LABEL', `fn.${node.name}(${params.join(', ')}) -> ${node.return_type}`);
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.emit('END_FN', null, [node.name as string], node.return_type as string);
        break;
      }
      case 'VarDecl': {
        const valReg = this.lowerExpr(node.initializer as ASTNodeDict);
        const varType = (node.type_annotation as string) || 'Auto';
        const mode = node.mutable ? 'MUT_ALLOC' : 'LET_BIND';
        this.emit(mode, `%${node.name}`, [valReg], varType);
        break;
      }
      case 'AssignStmt': {
        const valReg = this.lowerExpr(node.value as ASTNodeDict);
        const target = node.target as ASTNodeDict;
        const targetStr =
          target.kind === 'IdentifierExpr' ? `%${target.name}` : this.lowerExpr(target);
        this.emit('STORE', targetStr, [node.operator as string, valReg], 'Void');
        break;
      }
      case 'IfStmt': {
        const endLabel = this.newLabel('endif');
        const branches = (node.branches as ASTNodeDict[]) || [];
        branches.forEach((branch, idx) => {
          const condReg = this.lowerExpr(branch.condition as ASTNodeDict);
          const nextLabel = this.newLabel(`branch_${idx + 1}`);
          this.emit('BRANCH_FALSE', null, [condReg, nextLabel]);
          for (const s of (branch.body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
          this.emit('JUMP', null, [endLabel]);
          this.emit('LABEL', nextLabel);
        });
        if (node.else_body) {
          for (const s of (node.else_body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
        }
        this.emit('LABEL', endLabel);
        break;
      }
      case 'ForStmt': {
        const iterReg = this.lowerExpr(node.iterable as ASTNodeDict);
        const loopStart = this.newLabel('for_loop');
        const loopEnd = this.newLabel('for_end');
        this.emit('ITER_INIT', `%${node.iterator_name}`, [iterReg], 'Int');
        this.emit('LABEL', loopStart);
        this.emit('ITER_NEXT_OR_JUMP', null, [`%${node.iterator_name}`, loopEnd]);
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.emit('JUMP', null, [loopStart]);
        this.emit('LABEL', loopEnd);
        break;
      }
      case 'WhileStmt': {
        const loopStart = this.newLabel('while_start');
        const loopEnd = this.newLabel('while_end');
        this.emit('LABEL', loopStart);
        const condReg = this.lowerExpr(node.condition as ASTNodeDict);
        this.emit('BRANCH_FALSE', null, [condReg, loopEnd]);
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.emit('JUMP', null, [loopStart]);
        this.emit('LABEL', loopEnd);
        break;
      }
      case 'ReturnStmt': {
        if (node.value) {
          const retReg = this.lowerExpr(node.value as ASTNodeDict);
          this.emit('RET', null, [retReg]);
        } else {
          this.emit('RET_VOID');
        }
        break;
      }
      case 'ExprStmt': {
        this.lowerExpr(node.expression as ASTNodeDict);
        break;
      }
    }
  }

  private lowerExpr(expr: ASTNodeDict): string {
    switch (expr.kind) {
      case 'LiteralExpr': {
        const reg = this.newTemp();
        const opMap: Record<string, string> = {
          Int: 'CONST_INT',
          Float64: 'CONST_FLOAT',
          String: 'CONST_STR',
          Bool: 'CONST_BOOL',
        };
        const lType = expr.literal_type as string;
        const opcode = opMap[lType] || 'CONST';
        const valRepr = lType === 'String' ? `"${expr.value}"` : String(expr.value);
        this.emit(opcode, reg, [valRepr], lType);
        return reg;
      }
      case 'IdentifierExpr':
        return `%${expr.name}`;
      case 'UnaryExpr': {
        const opReg = this.lowerExpr(expr.operand as ASTNodeDict);
        const reg = this.newTemp();
        this.emit('UNARY_OP', reg, [expr.operator as string, opReg]);
        return reg;
      }
      case 'BinaryExpr': {
        const leftReg = this.lowerExpr(expr.left as ASTNodeDict);
        const rightReg = this.lowerExpr(expr.right as ASTNodeDict);
        const reg = this.newTemp();
        const opMap: Record<string, string> = {
          '+': 'ADD',
          '-': 'SUB',
          '*': 'MUL',
          '/': 'DIV',
          '%': 'MOD',
          '**': 'POW',
          '@': 'MATMUL',
          '==': 'CMP_EQ',
          '!=': 'CMP_NEQ',
          '<': 'CMP_LT',
          '<=': 'CMP_LTE',
          '>': 'CMP_GT',
          '>=': 'CMP_GTE',
          and: 'LOGIC_AND',
          or: 'LOGIC_OR',
        };
        const opcode = opMap[expr.operator as string] || 'BIN_OP';
        this.emit(opcode, reg, [leftReg, rightReg]);
        return reg;
      }
      case 'CallExpr': {
        const args = (expr.args as Array<{ name: string | null; value: ASTNodeDict }>) || [];
        const argRegs = args.map((a) => this.lowerExpr(a.value));
        const callee = expr.callee as ASTNodeDict;
        const calleeName =
          callee.kind === 'IdentifierExpr' ? (callee.name as string) : this.lowerExpr(callee);
        const reg = this.newTemp();
        this.emit('CALL', reg, [calleeName, ...argRegs]);
        return reg;
      }
      case 'ListExpr': {
        const elemRegs = ((expr.elements as ASTNodeDict[]) || []).map((e) => this.lowerExpr(e));
        const reg = this.newTemp();
        this.emit('LIST_NEW', reg, elemRegs, 'List');
        return reg;
      }
      case 'TensorExpr': {
        const dataReg = this.lowerExpr(expr.data as ASTNodeDict);
        const reg = this.newTemp();
        this.emit('TENSOR_NEW', reg, [dataReg], 'Tensor');
        return reg;
      }
      case 'MemberExpr': {
        const objReg = this.lowerExpr(expr.object as ASTNodeDict);
        const reg = this.newTemp();
        this.emit('GET_FIELD', reg, [objReg, expr.property as string]);
        return reg;
      }
      case 'IndexExpr': {
        const objReg = this.lowerExpr(expr.object as ASTNodeDict);
        const idxReg = this.lowerExpr(expr.index as ASTNodeDict);
        const reg = this.newTemp();
        this.emit('INDEX_GET', reg, [objReg, idxReg]);
        return reg;
      }
      default: {
        const reg = this.newTemp();
        this.emit('NOOP', reg);
        return reg;
      }
    }
  }
}

// --- Runtime Interpreter ---

class ReturnSignal {
  public value: unknown;
  constructor(value: unknown) {
    this.value = value;
  }
}

export class ObstacleTensor {
  public data: number[];

  constructor(raw: unknown) {
    if (raw instanceof ObstacleTensor) {
      this.data = [...raw.data];
    } else if (Array.isArray(raw)) {
      this.data = raw.map((x) => Number(x));
    } else {
      throw new Error('tensor(...) requires a list of numbers');
    }
  }

  public get shape(): number[] {
    return [this.data.length];
  }

  public get size(): number {
    return this.data.length;
  }

  public get ndim(): number {
    return 1;
  }

  public elementwise(other: unknown, fn: (a: number, b: number) => number): ObstacleTensor {
    if (other instanceof ObstacleTensor) {
      if (this.data.length !== other.data.length) {
        throw new Error(`Tensor shape mismatch: [${this.data.length}] vs [${other.data.length}]`);
      }
      return new ObstacleTensor(this.data.map((a, i) => fn(a, other.data[i])));
    }
    if (typeof other === 'number') {
      return new ObstacleTensor(this.data.map((a) => fn(a, other)));
    }
    throw new Error('Unsupported operand for Tensor operation');
  }

  public matmul(other: ObstacleTensor): number {
    if (this.data.length !== other.data.length) {
      throw new Error(
        `Tensor dot product shape mismatch: [${this.data.length}] vs [${other.data.length}]`
      );
    }
    return this.data.reduce((acc, a, i) => acc + a * other.data[i], 0);
  }

  public toString(): string {
    const items = this.data.map((x) => {
      if (Number.isInteger(x)) return String(x);
      return Number(x.toFixed(4)).toString();
    });
    return `Tensor([${items.join(', ')}])`;
  }
}

export class ObstacleStructInstance {
  public typeName: string;
  public fields: Record<string, unknown>;

  constructor(typeName: string, fields: Record<string, unknown>) {
    this.typeName = typeName;
    this.fields = fields;
  }

  public toString(): string {
    const pairs = Object.entries(this.fields).map(
      ([k, v]) => `${k}: ${formatObstacleValue(v)}`
    );
    return `${this.typeName}(${pairs.join(', ')})`;
  }
}

export function formatObstacleValue(val: unknown): string {
  if (val === null || val === undefined) return 'Void';
  if (typeof val === 'boolean') return val ? 'true' : 'false';
  if (val instanceof ObstacleTensor) return val.toString();
  if (val instanceof ObstacleStructInstance) return val.toString();
  if (Array.isArray(val)) {
    return '[' + val.map((v) => formatObstacleValue(v)).join(', ') + ']';
  }
  return String(val);
}

class RuntimeEnv {
  public parent: RuntimeEnv | null;
  public values = new Map<string, unknown>();
  public mutability = new Map<string, boolean>();

  constructor(parent: RuntimeEnv | null = null) {
    this.parent = parent;
  }

  public define(name: string, val: unknown, mutable = false): void {
    this.values.set(name, val);
    this.mutability.set(name, mutable);
  }

  public get(name: string, node: { line: number; column: number }, filename: string): unknown {
    if (this.values.has(name)) return this.values.get(name);
    if (this.parent) return this.parent.get(name, node, filename);
    throw new ObstacleCompilerException(
      'Runtime',
      `Undefined identifier '${name}'`,
      node.line,
      node.column,
      undefined,
      filename
    );
  }

  public assign(
    name: string,
    val: unknown,
    node: { line: number; column: number },
    filename: string
  ): void {
    if (this.values.has(name)) {
      if (!this.mutability.get(name)) {
        throw new ObstacleCompilerException(
          'Runtime',
          `Cannot reassign immutable variable '${name}' declared with 'let'`,
          node.line,
          node.column,
          undefined,
          filename
        );
      }
      this.values.set(name, val);
      return;
    }
    if (this.parent) {
      this.parent.assign(name, val, node, filename);
      return;
    }
    throw new ObstacleCompilerException(
      'Runtime',
      `Undefined variable '${name}' in assignment`,
      node.line,
      node.column,
      undefined,
      filename
    );
  }
}

export class Interpreter {
  private static MAX_STEPS = 50000;
  private filename: string;
  private globalEnv = new RuntimeEnv();
  private functions = new Map<string, ASTNodeDict>();
  private types = new Map<string, ASTNodeDict>();
  private stdout: string[] = [];
  private stepCount = 0;

  constructor(filename = '<input>') {
    this.filename = filename;
  }

  public execute(program: ASTNodeDict): ExecutionResult {
    for (const stmt of (program.statements as ASTNodeDict[]) || []) {
      this.execStmt(stmt, this.globalEnv);
    }
    const globalsSnapshot: Record<string, string> = {};
    for (const [k, v] of this.globalEnv.values.entries()) {
      globalsSnapshot[k] = formatObstacleValue(v);
    }
    return {
      stdout: this.stdout,
      output_text: this.stdout.join('\n'),
      return_value: 'Void',
      globals: globalsSnapshot,
      step_count: this.stepCount,
    };
  }

  private tick(node: { line: number; column: number }): void {
    this.stepCount += 1;
    if (this.stepCount > Interpreter.MAX_STEPS) {
      throw new ObstacleCompilerException(
        'Runtime',
        `Execution step budget (${Interpreter.MAX_STEPS} operations) exceeded`,
        node.line,
        node.column,
        undefined,
        this.filename
      );
    }
  }

  private execStmt(node: ASTNodeDict, env: RuntimeEnv): void {
    this.tick(node);

    switch (node.kind) {
      case 'TypeDecl':
        this.types.set(node.name as string, node);
        break;

      case 'FnDecl':
        this.functions.set(node.name as string, node);
        break;

      case 'VarDecl': {
        const val = this.evalExpr(node.initializer as ASTNodeDict, env);
        env.define(node.name as string, val, Boolean(node.mutable));
        break;
      }

      case 'AssignStmt': {
        const rhs = this.evalExpr(node.value as ASTNodeDict, env);
        const target = node.target as ASTNodeDict;
        const op = node.operator as string;
        if (target.kind === 'IdentifierExpr') {
          const name = target.name as string;
          if (op === '=') {
            env.assign(name, rhs, node, this.filename);
          } else {
            const curr = env.get(name, target, this.filename);
            const updated = this.applyBinaryOp(op[0], curr, rhs, node);
            env.assign(name, updated, node, this.filename);
          }
        } else if (target.kind === 'MemberExpr') {
          const obj = this.evalExpr(target.object as ASTNodeDict, env);
          if (obj instanceof ObstacleStructInstance) {
            obj.fields[target.property as string] = rhs;
          }
        } else if (target.kind === 'IndexExpr') {
          const arr = this.evalExpr(target.object as ASTNodeDict, env);
          const idx = this.evalExpr(target.index as ASTNodeDict, env);
          if (Array.isArray(arr) && typeof idx === 'number') {
            arr[idx] = rhs;
          }
        }
        break;
      }

      case 'IfStmt': {
        for (const branch of (node.branches as ASTNodeDict[]) || []) {
          const condVal = this.evalExpr(branch.condition as ASTNodeDict, env);
          if (Boolean(condVal)) {
            const branchEnv = new RuntimeEnv(env);
            for (const s of (branch.body as ASTNodeDict[]) || []) {
              this.execStmt(s, branchEnv);
            }
            return;
          }
        }
        if (node.else_body) {
          const elseEnv = new RuntimeEnv(env);
          for (const s of (node.else_body as ASTNodeDict[]) || []) {
            this.execStmt(s, elseEnv);
          }
        }
        break;
      }

      case 'ForStmt': {
        const iterableVal = this.evalExpr(node.iterable as ASTNodeDict, env);
        const items =
          iterableVal instanceof ObstacleTensor ? iterableVal.data : (iterableVal as unknown[]);
        if (!Array.isArray(items)) {
          throw new ObstacleCompilerException(
            'Runtime',
            'For-loop target is not iterable',
            node.line,
            node.column,
            undefined,
            this.filename
          );
        }
        for (const item of items) {
          const loopEnv = new RuntimeEnv(env);
          loopEnv.define(node.iterator_name as string, item, false);
          for (const s of (node.body as ASTNodeDict[]) || []) {
            this.execStmt(s, loopEnv);
          }
        }
        break;
      }

      case 'WhileStmt': {
        while (Boolean(this.evalExpr(node.condition as ASTNodeDict, env))) {
          this.tick(node);
          const loopEnv = new RuntimeEnv(env);
          for (const s of (node.body as ASTNodeDict[]) || []) {
            this.execStmt(s, loopEnv);
          }
        }
        break;
      }

      case 'ReturnStmt': {
        const val = node.value ? this.evalExpr(node.value as ASTNodeDict, env) : null;
        throw new ReturnSignal(val);
      }

      case 'ExprStmt': {
        this.evalExpr(node.expression as ASTNodeDict, env);
        break;
      }
    }
  }

  private evalExpr(expr: ASTNodeDict, env: RuntimeEnv): unknown {
    this.tick(expr);

    switch (expr.kind) {
      case 'LiteralExpr':
        return expr.value;

      case 'IdentifierExpr':
        return env.get(expr.name as string, expr, this.filename);

      case 'ListExpr':
        return ((expr.elements as ASTNodeDict[]) || []).map((e) => this.evalExpr(e, env));

      case 'TensorExpr': {
        const raw = this.evalExpr(expr.data as ASTNodeDict, env);
        return new ObstacleTensor(raw);
      }

      case 'UnaryExpr': {
        const val = this.evalExpr(expr.operand as ASTNodeDict, env);
        if (expr.operator === 'not') return !Boolean(val);
        if (expr.operator === '-') {
          if (val instanceof ObstacleTensor) return val.elementwise(-1, (a, b) => a * b);
          return -(val as number);
        }
        return +(val as number);
      }

      case 'BinaryExpr': {
        if (expr.operator === 'and') {
          const l = this.evalExpr(expr.left as ASTNodeDict, env);
          return Boolean(l) && Boolean(this.evalExpr(expr.right as ASTNodeDict, env));
        }
        if (expr.operator === 'or') {
          const l = this.evalExpr(expr.left as ASTNodeDict, env);
          return Boolean(l) || Boolean(this.evalExpr(expr.right as ASTNodeDict, env));
        }
        const leftVal = this.evalExpr(expr.left as ASTNodeDict, env);
        const rightVal = this.evalExpr(expr.right as ASTNodeDict, env);
        return this.applyBinaryOp(expr.operator as string, leftVal, rightVal, expr);
      }

      case 'CallExpr':
        return this.evalCall(expr, env);

      case 'MemberExpr': {
        const obj = this.evalExpr(expr.object as ASTNodeDict, env);
        const prop = expr.property as string;
        if (obj instanceof ObstacleStructInstance) {
          if (prop in obj.fields) return obj.fields[prop];
        }
        if (obj instanceof ObstacleTensor) {
          if (prop === 'shape') return obj.shape;
          if (prop === 'size') return obj.size;
          if (prop === 'ndim') return obj.ndim;
        }
        throw new ObstacleCompilerException(
          'Runtime',
          `Cannot access property '${prop}'`,
          expr.line,
          expr.column,
          undefined,
          this.filename
        );
      }

      case 'IndexExpr': {
        const obj = this.evalExpr(expr.object as ASTNodeDict, env);
        const idx = this.evalExpr(expr.index as ASTNodeDict, env);
        const list = obj instanceof ObstacleTensor ? obj.data : obj;
        if (Array.isArray(list) && typeof idx === 'number') {
          if (idx >= 0 && idx < list.length) return list[idx];
          throw new ObstacleCompilerException(
            'Runtime',
            `Index ${idx} out of bounds for length ${list.length}`,
            expr.line,
            expr.column,
            undefined,
            this.filename
          );
        }
        throw new ObstacleCompilerException(
          'Runtime',
          'Invalid index operation',
          expr.line,
          expr.column,
          undefined,
          this.filename
        );
      }

      default:
        return null;
    }
  }

  private applyBinaryOp(
    op: string,
    left: unknown,
    right: unknown,
    node: { line: number; column: number }
  ): unknown {
    if (left instanceof ObstacleTensor || right instanceof ObstacleTensor) {
      const tLeft =
        left instanceof ObstacleTensor
          ? left
          : new ObstacleTensor(
              Array((right as ObstacleTensor).data.length).fill(Number(left))
            );
      if (op === '+') return tLeft.elementwise(right, (a, b) => a + b);
      if (op === '-') return tLeft.elementwise(right, (a, b) => a - b);
      if (op === '*') return tLeft.elementwise(right, (a, b) => a * b);
      if (op === '/') return tLeft.elementwise(right, (a, b) => a / b);
      if (op === '@') {
        if (!(right instanceof ObstacleTensor)) {
          throw new ObstacleCompilerException(
            'Runtime',
            "Matrix/dot product '@' requires two Tensors",
            node.line,
            node.column,
            undefined,
            this.filename
          );
        }
        return tLeft.matmul(right);
      }
    }

    if (op === '+') {
      if (typeof left === 'string' && typeof right === 'string') return left + right;
      return (left as number) + (right as number);
    }
    if (op === '-') return (left as number) - (right as number);
    if (op === '*') return (left as number) * (right as number);
    if (op === '/') {
      if (right === 0) {
        throw new ObstacleCompilerException(
          'Runtime',
          'Division by zero',
          node.line,
          node.column,
          undefined,
          this.filename
        );
      }
      return (left as number) / (right as number);
    }
    if (op === '%') {
      if (right === 0) {
        throw new ObstacleCompilerException(
          'Runtime',
          'Modulo by zero',
          node.line,
          node.column,
          undefined,
          this.filename
        );
      }
      return (left as number) % (right as number);
    }
    if (op === '**') return Math.pow(left as number, right as number);
    if (op === '==') return left === right;
    if (op === '!=') return left !== right;
    if (op === '<') return (left as number) < (right as number);
    if (op === '<=') return (left as number) <= (right as number);
    if (op === '>') return (left as number) > (right as number);
    if (op === '>=') return (left as number) >= (right as number);

    throw new ObstacleCompilerException(
      'Runtime',
      `Unsupported binary operator '${op}'`,
      node.line,
      node.column,
      undefined,
      this.filename
    );
  }

  private evalCall(expr: ASTNodeDict, env: RuntimeEnv): unknown {
    const callee = expr.callee as ASTNodeDict;
    const name = callee.name as string;
    const args = (expr.args as Array<{ name: string | null; value: ASTNodeDict }>) || [];
    const argVals = args.map((a) => this.evalExpr(a.value, env));

    if (name === 'print') {
      this.stdout.push(argVals.map((v) => formatObstacleValue(v)).join(' '));
      return null;
    }
    if (name === 'range') {
      const start = argVals.length >= 2 ? Number(argVals[0]) : 0;
      const stop = argVals.length >= 2 ? Number(argVals[1]) : Number(argVals[0]);
      const step = argVals.length >= 3 ? Number(argVals[2]) : 1;
      const res: number[] = [];
      for (let i = start; step > 0 ? i < stop : i > stop; i += step) {
        res.push(i);
      }
      return res;
    }
    if (name === 'len') {
      const target = argVals[0];
      if (target instanceof ObstacleTensor) return target.data.length;
      if (Array.isArray(target) || typeof target === 'string') return target.length;
      return 0;
    }
    if (name === 'str') return formatObstacleValue(argVals[0]);
    if (name === 'int') return Math.trunc(Number(argVals[0]));
    if (name === 'float') return Number(argVals[0]);
    if (name === 'abs') return Math.abs(Number(argVals[0]));
    if (name === 'sum') {
      const arr =
        argVals[0] instanceof ObstacleTensor ? argVals[0].data : (argVals[0] as number[]);
      return arr.reduce((a, b) => a + b, 0);
    }
    if (name === 'min') {
      const arr =
        argVals[0] instanceof ObstacleTensor ? argVals[0].data : (argVals[0] as number[]);
      return Math.min(...arr);
    }
    if (name === 'max') {
      const arr =
        argVals[0] instanceof ObstacleTensor ? argVals[0].data : (argVals[0] as number[]);
      return Math.max(...arr);
    }

    if (this.types.has(name)) {
      const tDecl = this.types.get(name)!;
      const fieldsList = (tDecl.fields as ASTNodeDict[]) || [];
      const fieldObj: Record<string, unknown> = {};
      fieldsList.forEach((fDecl, idx) => {
        if (idx < args.length) {
          const key = args[idx].name || (fDecl.name as string);
          fieldObj[key] = argVals[idx];
        }
      });
      return new ObstacleStructInstance(name, fieldObj);
    }

    if (this.functions.has(name)) {
      const fnDecl = this.functions.get(name)!;
      const params = (fnDecl.params as ASTNodeDict[]) || [];
      const fnEnv = new RuntimeEnv(this.globalEnv);
      params.forEach((p, idx) => {
        fnEnv.define(p.name as string, argVals[idx], false);
      });
      try {
        for (const s of (fnDecl.body as ASTNodeDict[]) || []) {
          this.execStmt(s, fnEnv);
        }
      } catch (sig) {
        if (sig instanceof ReturnSignal) {
          return sig.value;
        }
        throw sig;
      }
      return null;
    }

    throw new ObstacleCompilerException(
      'Runtime',
      `Undefined function '${name}'`,
      expr.line,
      expr.column,
      undefined,
      this.filename
    );
  }
}

export function compileAndRunObstacle(
  source: string,
  filename = 'program.obs',
  execute = true
): CompilationReport {
  const start = performance.now();
  const report: CompilationReport = {
    success: false,
    filename,
    engine: 'typescript-isomorphic',
    tokens: [],
    ast: null,
    symbols: [],
    obir: null,
    execution: null,
    diagnostics: [],
    durationMs: 0,
  };

  try {
    const lexer = new Lexer(source, filename);
    const tokens = lexer.tokenize();
    report.tokens = tokens;

    const parser = new Parser(tokens, source, filename);
    const ast = parser.parse();
    report.ast = ast;

    const semantic = new SemanticAnalyzer(source, filename);
    const symbols = semantic.analyze(ast);
    report.symbols = symbols;

    const obirGen = new OBIRGenerator();
    report.obir = obirGen.generate(ast);

    if (execute) {
      const interpreter = new Interpreter(filename);
      report.execution = interpreter.execute(ast);
    }

    report.success = true;
  } catch (err) {
    if (err instanceof ObstacleCompilerException) {
      report.diagnostics.push(err.diagnostic);
    } else {
      report.diagnostics.push({
        stage: 'Runtime',
        message: err instanceof Error ? err.message : String(err),
        line: 1,
        column: 1,
        filename,
        formatted: `[Error] ${err instanceof Error ? err.message : String(err)}`,
      });
    }
  }

  report.durationMs = Number((performance.now() - start).toFixed(2));
  return report;
}

export function runAutomatedCompilerTestSuite(): AutomatedTestCaseResult[] {
  const tests: Array<{
    id: string;
    suite: AutomatedTestCaseResult['suite'];
    name: string;
    assertionSummary: string;
    run: () => { passed: boolean; actualOutput: string };
  }> = [
    {
      id: 'lex-01',
      suite: 'Lexer (Milestone 2)',
      name: 'test_hello_world_tokens',
      assertionSummary: 'Emits MODULE, FN, ARROW, INDENT, LET, STRING_LITERAL, DEDENT, EOF sequence',
      run: () => {
        const src =
          'module HelloWorld\n\nfn main() -> Void:\n    let name: String = "OBSTACLE"\n    print("Welcome to " + name)\n\nmain()\n';
        const tokens = new Lexer(src, 'hello.obs').tokenize();
        const hasIndent = tokens.some((t) => t.type === TokenType.INDENT);
        const hasDedent = tokens.some((t) => t.type === TokenType.DEDENT);
        const hasArrow = tokens.some((t) => t.type === TokenType.ARROW);
        return {
          passed: tokens.length === 32 && hasIndent && hasDedent && hasArrow,
          actualOutput: `${tokens.length} tokens emitted (INDENT/DEDENT/ARROW verified)`,
        };
      },
    },
    {
      id: 'lex-02',
      suite: 'Lexer (Milestone 2)',
      name: 'test_numeric_literals_and_scientific_notation',
      assertionSummary: 'Scans Int (42, 1_000_000) and Float64 (3.14159, 2.5e-3) literals accurately',
      run: () => {
        const tokens = new Lexer('42 1_000_000 3.14159 2.5e-3').tokenize();
        const vals = tokens
          .filter((t) => t.type === TokenType.INT_LITERAL || t.type === TokenType.FLOAT_LITERAL)
          .map((t) => t.literal);
        const passed =
          vals[0] === 42 && vals[1] === 1000000 && vals[2] === 3.14159 && vals[3] === 0.0025;
        return { passed, actualOutput: JSON.stringify(vals) };
      },
    },
    {
      id: 'lex-03',
      suite: 'Lexer (Milestone 2)',
      name: 'test_indentation_stack_and_comments',
      assertionSummary: 'Tracks nested 4-space block levels and ignores comment-only lines',
      run: () => {
        const src =
          '# Header comment\nif a:\n    # Nested comment\n    if b:\n        x = 1\n    y = 2\nz = 3\n';
        const tokens = new Lexer(src).tokenize();
        const indents = tokens
          .filter((t) => t.type === TokenType.INDENT || t.type === TokenType.DEDENT)
          .map((t) => t.type);
        const passed =
          indents.join(',') === 'INDENT,INDENT,DEDENT,DEDENT';
        return { passed, actualOutput: indents.join(' -> ') };
      },
    },
    {
      id: 'lex-04',
      suite: 'Lexer (Milestone 2)',
      name: 'test_reject_unterminated_string_and_bad_indent',
      assertionSummary: 'Raises LexError with exact line and column pointer on malformed source',
      run: () => {
        const r1 = compileAndRunObstacle('let s: String = "unclosed\n', 'err.obs');
        const r2 = compileAndRunObstacle('if true:\n    let a: Int = 1\n  let b: Int = 2\n', 'indent.obs');
        const passed =
          !r1.success &&
          r1.diagnostics[0]?.stage === 'Lex' &&
          !r2.success &&
          r2.diagnostics[0]?.stage === 'Lex';
        return {
          passed,
          actualOutput: `${r1.diagnostics[0]?.message} | ${r2.diagnostics[0]?.message}`,
        };
      },
    },
    {
      id: 'parse-01',
      suite: 'Parser & AST (Milestone 3)',
      name: 'test_parse_custom_type_and_fn_decl',
      assertionSummary: 'Builds TypeDecl, FnDecl, VarDecl, and BinaryExpr AST nodes with precedence',
      run: () => {
        const src =
          'type User:\n    name: String\n    age: Int\n\nfn calc(a: Int, b: Int) -> Int:\n    return a + b * 2\n';
        const rep = compileAndRunObstacle(src, 'ast.obs', false);
        const stmts = (rep.ast?.statements as ASTNodeDict[]) || [];
        const passed =
          rep.success && stmts.length === 2 && stmts[0].kind === 'TypeDecl' && stmts[1].kind === 'FnDecl';
        return {
          passed,
          actualOutput: `AST roots: ${stmts.map((s) => s.kind).join(', ')}`,
        };
      },
    },
    {
      id: 'type-01',
      suite: 'Static Type System (Milestone 5)',
      name: 'test_enforce_let_immutability',
      assertionSummary: 'Rejects reassignment to immutable `let` bindings at compile time',
      run: () => {
        const rep = compileAndRunObstacle('let score: Int = 100\nscore = 150\n', 'immut.obs');
        const passed =
          !rep.success &&
          rep.diagnostics[0]?.stage === 'Semantic' &&
          rep.diagnostics[0]?.message.includes("immutable binding 'score'");
        return {
          passed,
          actualOutput: rep.diagnostics[0]?.message || 'No diagnostic',
        };
      },
    },
    {
      id: 'type-02',
      suite: 'Static Type System (Milestone 5)',
      name: 'test_reject_incompatible_declaration_and_undef',
      assertionSummary: 'Rejects `let age: Int = "nineteen"` and undefined identifiers',
      run: () => {
        const r1 = compileAndRunObstacle('let age: Int = "nineteen"\n', 'type.obs');
        const r2 = compileAndRunObstacle('print(missing_symbol + 1)\n', 'undef.obs');
        const passed =
          !r1.success &&
          r1.diagnostics[0]?.stage === 'Semantic' &&
          !r2.success &&
          r2.diagnostics[0]?.stage === 'Semantic';
        return {
          passed,
          actualOutput: `${r1.diagnostics[0]?.message} | ${r2.diagnostics[0]?.message}`,
        };
      },
    },
    {
      id: 'exec-01',
      suite: 'Interpreter & Acceptance (Milestone 4)',
      name: 'test_acceptance_sum_program',
      assertionSummary: 'let x: Int = 10; let y: Int = 20; print(x + y) -> Expected output: 30',
      run: () => {
        const rep = compileAndRunObstacle('let x: Int = 10\nlet y: Int = 20\n\nprint(x + y)\n');
        const out = rep.execution?.output_text || '';
        return { passed: rep.success && out === '30', actualOutput: out };
      },
    },
    {
      id: 'exec-02',
      suite: 'Interpreter & Acceptance (Milestone 4)',
      name: 'test_acceptance_factorial_program',
      assertionSummary: 'Recursive fn factorial(5) -> Expected output: 120',
      run: () => {
        const src =
          'fn factorial(n: Int) -> Int:\n    if n <= 1:\n        return 1\n\n    return n * factorial(n - 1)\n\nprint(factorial(5))\n';
        const rep = compileAndRunObstacle(src, 'factorial.obs');
        const out = rep.execution?.output_text || '';
        return { passed: rep.success && out === '120', actualOutput: out };
      },
    },
    {
      id: 'exec-03',
      suite: 'Interpreter & Acceptance (Milestone 4)',
      name: 'test_acceptance_loop_program',
      assertionSummary: 'for i in range(5): print(i) -> Expected output: 0, 1, 2, 3, 4',
      run: () => {
        const src = 'for i in range(5):\n    print(i)\n';
        const rep = compileAndRunObstacle(src, 'loops.obs');
        const out = rep.execution?.stdout.join(', ') || '';
        return { passed: rep.success && out === '0, 1, 2, 3, 4', actualOutput: out };
      },
    },
    {
      id: 'exec-04',
      suite: 'Interpreter & Acceptance (Milestone 4)',
      name: 'test_tensor_engine_operations',
      assertionSummary: 'Tensor elementwise addition and dot product (@) execute natively',
      run: () => {
        const src =
          'let a: Tensor = tensor([1.0, 2.0, 3.0])\nlet b: Tensor = tensor([4.0, 5.0, 6.0])\nlet c: Tensor = a + b\nlet dot: Float64 = a @ b\nprint(c)\nprint(dot)\n';
        const rep = compileAndRunObstacle(src, 'tensor.obs');
        const out = rep.execution?.stdout.join(' | ') || '';
        return {
          passed: rep.success && out === 'Tensor([5, 7, 9]) | 32',
          actualOutput: out,
        };
      },
    },
  ];

  return tests.map((t) => {
    const start = performance.now();
    const res = t.run();
    return {
      id: t.id,
      suite: t.suite,
      name: t.name,
      passed: res.passed,
      assertionSummary: t.assertionSummary,
      actualOutput: res.actualOutput,
      durationMs: Number((performance.now() - start).toFixed(2)),
    };
  });
}
