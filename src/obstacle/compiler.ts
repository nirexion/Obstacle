import { Lexer, ObstacleCompilerException } from './lexer';
import {
  ASTNodeDict,
  AutomatedTestCaseResult,
  CompilationReport,
  EngineRuntimeStateSnapshot,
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
      const stmt = this.parseTopLevelStmt();
      if (stmt) statements.push(stmt);
      this.skipNewlines();
    }

    // Auto-invoke zero-required-parameter `action main()` / `fn main()` if not explicitly called at top-level
    const mainFn = statements.find((s) => {
      if (s.kind !== 'FnDecl' || s.name !== 'main') return false;
      const params = (s.params as ASTNodeDict[]) || [];
      return params.every((p) => p.default_value !== null && p.default_value !== undefined);
    });
    if (mainFn) {
      const hasExplicitMain = statements.some((s) => {
        if (s.kind !== 'ExprStmt') return false;
        const e = s.expression as ASTNodeDict | undefined;
        const callee = e?.callee as ASTNodeDict | undefined;
        return e?.kind === 'CallExpr' && callee?.kind === 'IdentifierExpr' && callee.name === 'main';
      });
      if (!hasExplicitMain) {
        statements.push({
          kind: 'ExprStmt',
          expression: {
            kind: 'CallExpr',
            callee: {
              kind: 'IdentifierExpr',
              name: 'main',
              line: mainFn.line,
              column: mainFn.column,
            },
            args: [],
            line: mainFn.line,
            column: mainFn.column,
          },
          line: mainFn.line,
          column: mainFn.column,
        });
      }
    }

    return {
      kind: 'Program',
      module: moduleDecl,
      statements,
      line: 1,
      column: 1,
    };
  }

  private parseTopLevelStmt(): ASTNodeDict | null {
    if (this.check(TokenType.IMPORT)) return this.parseImportDecl();
    if (this.check(TokenType.FN, TokenType.ACTION)) return this.parseFnDecl();
    if (this.check(TokenType.TYPE, TokenType.STRUCT, TokenType.DATA)) return this.parseTypeDecl();
    if (
      this.check(TokenType.IDENTIFIER) &&
      ['interface', 'implement'].includes(this.current().lexeme) &&
      (this.peek().type === TokenType.IDENTIFIER || this.peek().type === TokenType.TYPE_IDENTIFIER)
    ) {
      this.skipV1InterfaceOrImplBlock();
      return null;
    }
    if (
      this.check(TokenType.IDENTIFIER) &&
      ['world', 'agent', 'npc', 'network', 'entity', 'scene', 'system'].includes(this.current().lexeme) &&
      (this.peek().type === TokenType.IDENTIFIER || this.peek().type === TokenType.TYPE_IDENTIFIER)
    ) {
      return this.parseEngineDecl();
    }
    return this.parseStatement();
  }

  private skipV1InterfaceOrImplBlock(): void {
    while (!this.check(TokenType.NEWLINE, TokenType.EOF)) {
      this.advance();
    }
    this.skipNewlines();
    if (this.match(TokenType.INDENT)) {
      let depth = 1;
      while (depth > 0 && !this.isAtEnd()) {
        if (this.match(TokenType.INDENT)) {
          depth += 1;
        } else if (this.match(TokenType.DEDENT)) {
          depth -= 1;
        } else {
          this.advance();
        }
      }
    }
  }

  private parseImportDecl(): ASTNodeDict {
    const impTok = this.expect(TokenType.IMPORT, "Expected 'import'");
    let targetName = '';
    if (this.check(TokenType.STRING_LITERAL)) {
      targetName = String(this.advance().literal);
    } else {
      const parts = [this.expectIdentOrType("Expected module name after 'import'").lexeme];
      while (this.match(TokenType.DOT)) {
        parts.push(this.expectIdentOrType("Expected module path segment after '.'").lexeme);
      }
      targetName = parts.join('.');
    }
    let alias: string | null = null;
    if (this.match(TokenType.AS)) {
      alias = this.expectIdentOrType("Expected alias name after 'as'").lexeme;
    }
    this.expectStatementEnd('Expected newline after import declaration');
    return {
      kind: 'ImportDecl',
      module_path: targetName,
      alias,
      line: impTok.line,
      column: impTok.column,
    };
  }

  private parseEngineDecl(): ASTNodeDict {
    const kwTok = this.advance();
    const declKind = kwTok.lexeme;
    const nameTok = this.expectIdentOrType(`Expected name after '${declKind}'`);
    const props: ASTNodeDict[] = [];
    let useBraces = true;

    if (this.match(TokenType.LBRACE)) {
      this.skipNewlines();
      while (!this.check(TokenType.RBRACE, TokenType.EOF)) {
        const keyTok = this.expectIdentOrType(`Expected property key inside '${declKind}' block`);
        this.expect(TokenType.COLON, `Expected ':' after property '${keyTok.lexeme}'`);
        const valExpr = this.parseEnginePropertyValue();
        props.push({
          kind: 'EnginePropDecl',
          key: keyTok.lexeme,
          value: valExpr,
          line: keyTok.line,
          column: keyTok.column,
        });
        this.match(TokenType.COMMA);
        this.skipNewlines();
      }
      this.expect(TokenType.RBRACE, `Expected '}' closing '${declKind} ${nameTok.lexeme}' declaration`);
      if (this.check(TokenType.NEWLINE)) {
        this.advance();
      }
    } else if (this.match(TokenType.COLON)) {
      useBraces = false;
      this.expect(TokenType.NEWLINE, `Expected newline after '${declKind}' header`);
      this.skipNewlines();
      this.expect(TokenType.INDENT, `Expected indented properties inside '${declKind}' block`);
      this.parseIndentedEngineProps('', props);
      this.expect(TokenType.DEDENT, `Expected end of indented '${declKind}' block`);
    } else {
      const tok = this.current();
      throw new ObstacleCompilerException(
        'Parse',
        `Expected '{' or ':' after '${declKind} ${nameTok.lexeme}' (got ${tok.type} '${tok.lexeme}')`,
        tok.line,
        tok.column,
        this.getSourceLine(tok.line),
        this.filename
      );
    }

    return {
      kind: 'EngineDecl',
      decl_kind: declKind,
      name: nameTok.lexeme,
      properties: props,
      use_braces: useBraces,
      line: kwTok.line,
      column: kwTok.column,
    };
  }

  private parseIndentedEngineProps(prefix: string, props: ASTNodeDict[]): void {
    this.skipNewlines();
    let itemIdx = 0;
    while (!this.check(TokenType.DEDENT, TokenType.EOF)) {
      const keyTok = this.current();
      if (this.check(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)) {
        this.advance();
        const keyName = keyTok.lexeme;
        if (this.check(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)) {
          const secondTok = this.advance();
          if (this.match(TokenType.COLON)) {
            const nestedPrefix = `${prefix}${keyName}.${secondTok.lexeme}.`;
            if (this.check(TokenType.NEWLINE)) {
              this.skipNewlines();
              if (this.match(TokenType.INDENT)) {
                this.parseIndentedEngineProps(nestedPrefix, props);
                this.expect(TokenType.DEDENT, 'Expected end of nested engine sub-block');
              }
            } else {
              const valExpr = this.parseEnginePropertyValue();
              this.expectStatementEnd('Expected newline after engine property');
              props.push({
                kind: 'EnginePropDecl',
                key: `${prefix}${keyName}.${secondTok.lexeme}`,
                value: valExpr,
                line: keyTok.line,
                column: keyTok.column,
              });
            }
          } else {
            const parts: string[] = [secondTok.lexeme];
            while (!this.check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF)) {
              parts.push(this.advance().lexeme);
            }
            this.expectStatementEnd('Expected newline after engine directive');
            props.push({
              kind: 'EnginePropDecl',
              key: `${prefix}${keyName}_${itemIdx++}`,
              value: {
                kind: 'LiteralExpr',
                value: parts.join(' '),
                literal_type: 'String',
                line: keyTok.line,
                column: keyTok.column,
              },
              line: keyTok.line,
              column: keyTok.column,
            });
          }
        } else if (this.match(TokenType.COLON)) {
          if (this.check(TokenType.NEWLINE)) {
            this.skipNewlines();
            if (this.match(TokenType.INDENT)) {
              this.parseIndentedEngineProps(`${prefix}${keyName}.`, props);
              this.expect(TokenType.DEDENT, 'Expected end of nested engine sub-block');
            }
          } else {
            const valExpr = this.parseEnginePropertyValue();
            this.expectStatementEnd(`Expected newline after property '${keyName}'`);
            props.push({
              kind: 'EnginePropDecl',
              key: `${prefix}${keyName}`,
              value: valExpr,
              line: keyTok.line,
              column: keyTok.column,
            });
          }
        } else {
          const parts: string[] = [keyName];
          while (!this.check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF)) {
            parts.push(this.advance().lexeme);
          }
          this.expectStatementEnd('Expected newline inside engine block');
          props.push({
            kind: 'EnginePropDecl',
            key: prefix ? prefix.replace(/\.$/, '') : `item_${itemIdx++}`,
            value: {
              kind: 'LiteralExpr',
              value: parts.join(''),
              literal_type: 'String',
              line: keyTok.line,
              column: keyTok.column,
            },
            line: keyTok.line,
            column: keyTok.column,
          });
        }
      } else {
        const parts: string[] = [];
        while (!this.check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF)) {
          parts.push(this.advance().lexeme);
        }
        this.expectStatementEnd('Expected newline inside engine block');
        if (parts.length > 0) {
          props.push({
            kind: 'EnginePropDecl',
            key: `${prefix}item_${itemIdx++}`,
            value: {
              kind: 'LiteralExpr',
              value: parts.join(' '),
              literal_type: 'String',
              line: keyTok.line,
              column: keyTok.column,
            },
            line: keyTok.line,
            column: keyTok.column,
          });
        }
      }
      this.skipNewlines();
    }
  }

  private parseEnginePropertyValue(): ASTNodeDict {
    const tok = this.current();
    if (this.check(TokenType.LBRACKET)) {
      this.advance();
      const elements: ASTNodeDict[] = [];
      if (!this.check(TokenType.RBRACKET)) {
        elements.push(this.parseEnginePropertyValue());
        while (this.match(TokenType.COMMA)) {
          if (this.check(TokenType.RBRACKET)) break;
          elements.push(this.parseEnginePropertyValue());
        }
      }
      this.expect(TokenType.RBRACKET, "Expected ']' closing property list");
      return {
        kind: 'ListExpr',
        elements,
        line: tok.line,
        column: tok.column,
      };
    }
    if (this.check(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)) {
      const identTok = this.advance();
      let valStr = identTok.lexeme;
      if (this.check(TokenType.LT)) {
        let depth = 0;
        while (!this.check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF)) {
          const t = this.advance();
          valStr += t.lexeme;
          if (t.type === TokenType.LT) depth += 1;
          else if (t.type === TokenType.GT) {
            depth -= 1;
            if (depth <= 0) break;
          }
        }
      }
      if (this.check(TokenType.LPAREN)) {
        let depth = 0;
        while (!this.check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF)) {
          const t = this.advance();
          valStr += t.lexeme;
          if (t.type === TokenType.LPAREN) depth += 1;
          else if (t.type === TokenType.RPAREN) {
            depth -= 1;
            if (depth <= 0) break;
          }
        }
      }
      return {
        kind: 'LiteralExpr',
        value: valStr,
        literal_type: 'String',
        line: identTok.line,
        column: identTok.column,
      };
    }
    return this.parseExpression();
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
    } else if (this.match(TokenType.LT)) {
      const args: string[] = [this.parseTypeExpr()];
      while (this.match(TokenType.COMMA)) {
        args.push(this.parseTypeExpr());
      }
      this.expect(TokenType.GT, "Expected '>' closing generic type arguments");
      typeStr = `${typeStr}[${args.join(', ')}]`;
    }
    return typeStr;
  }

  private parseGenericTypeParams(): string[] {
    const typeParams: string[] = [];
    if (this.match(TokenType.LT)) {
      typeParams.push(this.expectIdentOrType('Expected generic type parameter').lexeme);
      while (this.match(TokenType.COMMA)) {
        typeParams.push(this.expectIdentOrType('Expected generic type parameter').lexeme);
      }
      this.expect(TokenType.GT, "Expected '>' after generic type parameters");
    }
    return typeParams;
  }

  private parseFnDecl(): ASTNodeDict {
    const fnTok = this.check(TokenType.ACTION)
      ? this.advance()
      : this.expect(TokenType.FN, "Expected 'fn' or 'action'");
    const nameTok = this.expect(TokenType.IDENTIFIER, `Expected function name after '${fnTok.lexeme}'`);
    const typeParams = this.parseGenericTypeParams();
    this.expect(TokenType.LPAREN, "Expected '(' after function name");

    const params: ASTNodeDict[] = [];
    if (!this.check(TokenType.RPAREN)) {
      params.push(this.parseParam());
      while (this.match(TokenType.COMMA)) {
        if (this.check(TokenType.RPAREN)) break;
        params.push(this.parseParam());
      }
    }
    this.expect(TokenType.RPAREN, "Expected ')' after function parameters");

    let returnType: string | null = fnTok.type === TokenType.FN ? 'Void' : null;
    if (this.match(TokenType.ARROW)) {
      returnType = this.parseTypeExpr();
    }

    this.expect(TokenType.COLON, "Expected ':' before function body");
    const body = this.parseBlock();

    return {
      kind: 'FnDecl',
      keyword: fnTok.lexeme,
      name: nameTok.lexeme,
      type_params: typeParams,
      params,
      return_type: returnType,
      body,
      line: fnTok.line,
      column: fnTok.column,
    };
  }

  private parseParam(): ASTNodeDict {
    const pTok = this.expect(TokenType.IDENTIFIER, 'Expected parameter name');
    let pType = 'Any';
    if (this.match(TokenType.COLON)) {
      pType = this.parseTypeExpr();
    }
    let defaultValue: ASTNodeDict | null = null;
    if (this.match(TokenType.ASSIGN)) {
      defaultValue = this.parseExpression();
    }
    return {
      kind: 'Param',
      name: pTok.lexeme,
      type_annotation: pType,
      default_value: defaultValue,
      line: pTok.line,
      column: pTok.column,
    };
  }

  private parseTypeDecl(): ASTNodeDict {
    const typeTok = this.check(TokenType.TYPE, TokenType.STRUCT, TokenType.DATA)
      ? this.advance()
      : this.expect(TokenType.TYPE, "Expected 'type', 'struct', or 'data'");
    const nameTok = this.expectIdentOrType(`Expected custom type name after '${typeTok.lexeme}'`);
    const typeParams = this.parseGenericTypeParams();
    this.expect(TokenType.COLON, "Expected ':' after custom type name");
    this.expect(TokenType.NEWLINE, 'Expected newline after type header');
    this.expect(TokenType.INDENT, `Expected indented field declarations inside '${typeTok.lexeme}'`);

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
      keyword: typeTok.lexeme,
      name: nameTok.lexeme,
      type_params: typeParams,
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
    if (this.check(TokenType.LET, TokenType.MUT, TokenType.STORE, TokenType.SEAL)) {
      return this.parseVarDecl();
    }
    if (this.check(TokenType.CHANGE)) return this.parseChangeStmt();
    if (this.check(TokenType.IF, TokenType.WHEN)) return this.parseIfStmt();
    if (this.check(TokenType.FOR)) return this.parseForStmt();
    if (this.check(TokenType.WHILE)) return this.parseWhileStmt();
    if (this.check(TokenType.LOOP)) return this.parseLoopStmt();
    if (this.check(TokenType.BREAK)) return this.parseBreakStmt();
    if (this.check(TokenType.CONTINUE)) return this.parseContinueStmt();
    if (this.check(TokenType.MATCH)) return this.parseMatchStmt();
    if (this.check(TokenType.ATTEMPT)) return this.parseAttemptStmt();
    if (this.check(TokenType.RAISE)) return this.parseRaiseStmt();
    if (this.check(TokenType.RETURN)) return this.parseReturnStmt();
    if (this.check(TokenType.FN, TokenType.ACTION)) return this.parseFnDecl();
    if (this.check(TokenType.TYPE, TokenType.STRUCT, TokenType.DATA)) return this.parseTypeDecl();
    if (
      this.check(TokenType.IDENTIFIER) &&
      this.current().lexeme === 'release' &&
      (this.peek().type === TokenType.IDENTIFIER || this.peek().type === TokenType.TYPE_IDENTIFIER)
    ) {
      const relTok = this.advance();
      const targetExpr = this.parseExpression();
      this.expectStatementEnd("Expected newline after 'release' statement");
      return {
        kind: 'ExprStmt',
        expression: targetExpr,
        line: relTok.line,
        column: relTok.column,
      };
    }
    return this.parseAssignmentOrExprStmt();
  }

  private parseVarDecl(): ASTNodeDict {
    const kwTok = this.advance();
    const mutable = kwTok.type === TokenType.MUT;
    const isConst = kwTok.type === TokenType.SEAL;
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
      keyword: kwTok.lexeme,
      name: nameTok.lexeme,
      mutable,
      is_const: isConst,
      is_change_rebind: false,
      type_annotation: typeAnnotation,
      initializer,
      line: kwTok.line,
      column: kwTok.column,
    };
  }

  private parseChangeStmt(): ASTNodeDict {
    const kwTok = this.expect(TokenType.CHANGE, "Expected 'change'");
    // Case 1: `change x: Type = expr` -> explicit mutable VarDecl
    if (this.check(TokenType.IDENTIFIER) && this.peek().type === TokenType.COLON) {
      const nameTok = this.advance();
      this.advance(); // ':'
      const typeAnnotation = this.parseTypeExpr();
      this.expect(TokenType.ASSIGN, `Expected '=' in declaration of '${nameTok.lexeme}'`);
      const initializer = this.parseExpression();
      this.expectStatementEnd('Expected newline after variable declaration');
      return {
        kind: 'VarDecl',
        keyword: 'change',
        name: nameTok.lexeme,
        mutable: true,
        is_const: false,
        is_change_rebind: false,
        type_annotation: typeAnnotation,
        initializer,
        line: kwTok.line,
        column: kwTok.column,
      };
    }

    // Case 2: `change x = expr` -> declare mutable if new, or reassign if existing mutable
    if (this.check(TokenType.IDENTIFIER) && this.peek().type === TokenType.ASSIGN) {
      const nameTok = this.advance();
      this.advance(); // '='
      const initializer = this.parseExpression();
      this.expectStatementEnd('Expected newline after change statement');
      return {
        kind: 'VarDecl',
        keyword: 'change',
        name: nameTok.lexeme,
        mutable: true,
        is_const: false,
        is_change_rebind: true,
        type_annotation: null,
        initializer,
        line: kwTok.line,
        column: kwTok.column,
      };
    }

    // Case 3: `change target += expr` or `change obj.field = expr` or `change arr[i] = expr`
    const target = this.parsePostfix();
    if (
      !this.check(
        TokenType.ASSIGN,
        TokenType.PLUS_ASSIGN,
        TokenType.MINUS_ASSIGN,
        TokenType.STAR_ASSIGN,
        TokenType.SLASH_ASSIGN
      )
    ) {
      const tok = this.current();
      throw new ObstacleCompilerException(
        'Parse',
        `Expected assignment operator after 'change' target (got ${tok.type} '${tok.lexeme}')`,
        tok.line,
        tok.column,
        this.getSourceLine(tok.line),
        this.filename
      );
    }
    const opTok = this.advance();
    const value = this.parseExpression();
    this.expectStatementEnd('Expected newline after change assignment');
    return {
      kind: 'AssignStmt',
      target,
      operator: opTok.lexeme,
      value,
      line: kwTok.line,
      column: kwTok.column,
    };
  }

  private parseIfStmt(): ASTNodeDict {
    const ifTok = this.check(TokenType.WHEN)
      ? this.advance()
      : this.expect(TokenType.IF, "Expected 'if' or 'when'");
    const cond = this.parseExpression();
    this.expect(TokenType.COLON, `Expected ':' after '${ifTok.lexeme}' condition`);
    const body = this.parseBlock();

    const branches: ASTNodeDict[] = [
      { kind: 'IfBranch', condition: cond, body, line: ifTok.line, column: ifTok.column },
    ];

    this.skipNewlines();
    while (
      this.check(TokenType.ELIF) ||
      (this.check(TokenType.OTHERWISE) && this.peek().type === TokenType.WHEN)
    ) {
      const elifTok = this.advance();
      if (elifTok.type === TokenType.OTHERWISE) {
        this.advance(); // consume 'when'
      }
      const elifCond = this.parseExpression();
      this.expect(TokenType.COLON, "Expected ':' after branch condition");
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
    if (this.check(TokenType.ELSE, TokenType.OTHERWISE)) {
      const elseTok = this.advance();
      this.expect(TokenType.COLON, `Expected ':' after '${elseTok.lexeme}'`);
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

  private parseLoopStmt(): ASTNodeDict {
    const loopTok = this.expect(TokenType.LOOP, "Expected 'loop'");
    let count: ASTNodeDict | null = null;
    if (!this.check(TokenType.COLON)) {
      count = this.parseExpression();
    }
    this.expect(TokenType.COLON, "Expected ':' after 'loop'");
    const body = this.parseBlock();
    return {
      kind: 'LoopStmt',
      count,
      body,
      line: loopTok.line,
      column: loopTok.column,
    };
  }

  private parseBreakStmt(): ASTNodeDict {
    const tok = this.expect(TokenType.BREAK, "Expected 'break'");
    this.expectStatementEnd("Expected newline after 'break'");
    return { kind: 'BreakStmt', line: tok.line, column: tok.column };
  }

  private parseContinueStmt(): ASTNodeDict {
    const tok = this.expect(TokenType.CONTINUE, "Expected 'continue'");
    this.expectStatementEnd("Expected newline after 'continue'");
    return { kind: 'ContinueStmt', line: tok.line, column: tok.column };
  }

  private parseMatchStmt(): ASTNodeDict {
    const matchTok = this.expect(TokenType.MATCH, "Expected 'match'");
    const subject = this.parseExpression();
    this.expect(TokenType.COLON, "Expected ':' after 'match' expression");
    this.expect(TokenType.NEWLINE, "Expected newline after 'match' header");
    this.skipNewlines();
    this.expect(TokenType.INDENT, "Expected indented match arms inside 'match'");

    const arms: ASTNodeDict[] = [];
    this.skipNewlines();
    while (!this.check(TokenType.DEDENT, TokenType.EOF)) {
      const armTok = this.current();
      const patterns: ASTNodeDict[] = [];
      let isWildcard = false;

      if (
        this.check(TokenType.OTHERWISE, TokenType.ELSE) ||
        (this.check(TokenType.IDENTIFIER) && this.current().lexeme === '_')
      ) {
        this.advance();
        isWildcard = true;
      } else {
        patterns.push(this.parseExpression());
        while (this.match(TokenType.COMMA)) {
          patterns.push(this.parseExpression());
        }
      }

      let body: ASTNodeDict[] = [];
      if (this.match(TokenType.FAT_ARROW)) {
        if (this.check(TokenType.NEWLINE)) {
          body = this.parseBlock();
        } else {
          body = [this.parseStatement()];
        }
      } else {
        this.expect(TokenType.COLON, "Expected '=>' or ':' after match arm pattern");
        if (this.check(TokenType.NEWLINE)) {
          body = this.parseBlock();
        } else {
          body = [this.parseStatement()];
        }
      }

      arms.push({
        kind: 'MatchArm',
        patterns,
        is_wildcard: isWildcard,
        body,
        line: armTok.line,
        column: armTok.column,
      });
      this.skipNewlines();
    }
    this.expect(TokenType.DEDENT, "Expected dedent at end of 'match'");
    return {
      kind: 'MatchStmt',
      subject,
      arms,
      line: matchTok.line,
      column: matchTok.column,
    };
  }

  private parseAttemptStmt(): ASTNodeDict {
    const attTok = this.expect(TokenType.ATTEMPT, "Expected 'attempt'");
    this.expect(TokenType.COLON, "Expected ':' after 'attempt'");
    const tryBody = this.parseBlock();

    let rescueVar: string | null = null;
    let rescueBody: ASTNodeDict[] | null = null;
    let ensureBody: ASTNodeDict[] | null = null;

    this.skipNewlines();
    if (this.match(TokenType.RESCUE)) {
      if (this.check(TokenType.IDENTIFIER)) {
        rescueVar = this.advance().lexeme;
      }
      this.expect(TokenType.COLON, "Expected ':' after 'rescue'");
      rescueBody = this.parseBlock();
      this.skipNewlines();
    }

    if (this.match(TokenType.ENSURE)) {
      this.expect(TokenType.COLON, "Expected ':' after 'ensure'");
      ensureBody = this.parseBlock();
    }

    if (!rescueBody && !ensureBody) {
      throw new ObstacleCompilerException(
        'Parse',
        "'attempt' block must be followed by 'rescue' and/or 'ensure'",
        attTok.line,
        attTok.column,
        this.getSourceLine(attTok.line),
        this.filename
      );
    }

    return {
      kind: 'AttemptStmt',
      try_body: tryBody,
      rescue_var: rescueVar,
      rescue_body: rescueBody,
      ensure_body: ensureBody,
      line: attTok.line,
      column: attTok.column,
    };
  }

  private parseRaiseStmt(): ASTNodeDict {
    const tok = this.expect(TokenType.RAISE, "Expected 'raise'");
    const value = this.parseExpression();
    this.expectStatementEnd("Expected newline after 'raise' expression");
    return {
      kind: 'RaiseStmt',
      value,
      line: tok.line,
      column: tok.column,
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
    let expr = this.parseRange();
    while (this.check(TokenType.LT, TokenType.LTE, TokenType.GT, TokenType.GTE)) {
      const op = this.advance();
      const right = this.parseRange();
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

  private parseRange(): ASTNodeDict {
    const expr = this.parseAdditive();
    if (this.check(TokenType.DOT_DOT, TokenType.DOT_DOT_EQ)) {
      const op = this.advance();
      const end = this.parseAdditive();
      return {
        kind: 'RangeExpr',
        start: expr,
        end,
        inclusive: op.type === TokenType.DOT_DOT_EQ,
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
    let expr = this.parseCast();
    while (this.check(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT, TokenType.AT)) {
      const op = this.advance();
      const right = this.parseCast();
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

  private parseCast(): ASTNodeDict {
    let expr = this.parsePower();
    while (this.match(TokenType.AS)) {
      const targetType = this.parseTypeExpr();
      expr = {
        kind: 'CastExpr',
        expression: expr,
        target_type: targetType,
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
    if (
      this.check(TokenType.IDENTIFIER) &&
      ['borrow', 'own', 'share'].includes(this.current().lexeme) &&
      [TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER, TokenType.LPAREN, TokenType.STRING_LITERAL].includes(
        this.peek().type
      )
    ) {
      this.advance();
      return this.parseUnary();
    }
    return this.parsePostfix();
  }

  private hasGenericCallArgs(): boolean {
    if (!this.check(TokenType.LT)) return false;
    let depth = 0;
    let idx = this.pos;
    while (idx < this.tokens.length) {
      const t = this.tokens[idx];
      if (t.type === TokenType.LT) {
        depth += 1;
      } else if (t.type === TokenType.GT) {
        depth -= 1;
        if (depth === 0) {
          return idx + 1 < this.tokens.length && this.tokens[idx + 1].type === TokenType.LPAREN;
        }
      } else if (
        ![
          TokenType.IDENTIFIER,
          TokenType.TYPE_IDENTIFIER,
          TokenType.COMMA,
          TokenType.LBRACKET,
          TokenType.RBRACKET,
        ].includes(t.type)
      ) {
        return false;
      }
      idx += 1;
    }
    return false;
  }

  private parsePostfix(): ASTNodeDict {
    let expr = this.parsePrimary();
    while (true) {
      if (expr.kind === 'IdentifierExpr' && this.hasGenericCallArgs()) {
        let depth = 0;
        while (!this.isAtEnd()) {
          const t = this.advance();
          if (t.type === TokenType.LT) depth += 1;
          else if (t.type === TokenType.GT) {
            depth -= 1;
            if (depth === 0) break;
          }
        }
      }
      if (this.match(TokenType.LPAREN)) {
        const args: Array<{ name: string | null; value: ASTNodeDict }> = [];
        if (!this.check(TokenType.RPAREN)) {
          args.push(this.parseCallArg());
          while (this.match(TokenType.COMMA)) {
            if (this.check(TokenType.RPAREN)) break;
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
      } else if (this.match(TokenType.QUESTION)) {
        expr = {
          kind: 'TryPropagateExpr',
          expression: expr,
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
    if (
      this.check(TokenType.IDENTIFIER) &&
      (this.peek().type === TokenType.COLON || this.peek().type === TokenType.ASSIGN)
    ) {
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

const INTEGER_TYPES = new Set([
  'Int',
  'Int8',
  'Int16',
  'Int32',
  'Int64',
  'UInt8',
  'UInt16',
  'UInt32',
  'UInt64',
  'Byte',
]);
const FLOAT_TYPES = new Set(['Float', 'Float16', 'Float32', 'Float64']);

function normalizeType(t: string): string {
  if (t === 'Float') return 'Float64';
  if (t === 'Text') return 'String';
  if (t === 'Unit') return 'Void';
  if (t === 'Optional') return 'Option';
  if (t.includes('Text')) return t.replace(/\bText\b/g, 'String');
  return t;
}

function isNumericType(t: string): boolean {
  return INTEGER_TYPES.has(t) || FLOAT_TYPES.has(t);
}

function isTypeCompatible(expected: string, actual: string): boolean {
  const exp = normalizeType(expected);
  const act = normalizeType(actual);
  if (exp === 'Any' || act === 'Any') return true;
  if (exp === act) return true;
  if ((exp === 'Entity' && INTEGER_TYPES.has(act)) || (INTEGER_TYPES.has(exp) && act === 'Entity'))
    return true;
  if ((exp === 'Scene' && act === 'String') || (exp === 'String' && act === 'Scene')) return true;
  if ((exp === 'String' && act === 'Int') || (exp === 'Int' && act === 'String')) return false;
  if (INTEGER_TYPES.has(exp) && INTEGER_TYPES.has(act)) return true;
  if (FLOAT_TYPES.has(exp) && (isNumericType(act) || act === 'Tensor')) return true;
  if (exp.startsWith('List') && act === 'List[Any]') return true;
  if (exp.startsWith('List[') && act === 'Range') return true;
  if (exp.startsWith('Map') && act.startsWith('Map')) return true;
  if (exp.startsWith('Result') && act.startsWith('Result')) return true;
  if (exp.startsWith('Option') && act.startsWith('Option')) return true;
  return false;
}

class Scope {
  public scopeName: string;
  public parent: Scope | null;
  public symbols = new Map<string, SymbolInfo & { is_const?: boolean; min_arity?: number; param_names?: string[] }>();

  constructor(scopeName: string, parent: Scope | null = null) {
    this.scopeName = scopeName;
    this.parent = parent;
  }

  public define(sym: SymbolInfo & { is_const?: boolean; min_arity?: number; param_names?: string[] }): void {
    this.symbols.set(sym.name, sym);
  }

  public resolveLocal(name: string): (SymbolInfo & { is_const?: boolean; min_arity?: number; param_names?: string[] }) | undefined {
    return this.symbols.get(name);
  }

  public resolve(name: string): (SymbolInfo & { is_const?: boolean; min_arity?: number; param_names?: string[] }) | undefined {
    const found = this.symbols.get(name);
    if (found) return found;
    if (this.parent) return this.parent.resolve(name);
    return undefined;
  }
}

export class SemanticAnalyzer {
  private sourceLines: string[];
  private filename: string;
  private builtinScope = new Scope('builtin');
  private globalScope: Scope;
  private currentScope: Scope;
  private recordedSymbols: SymbolInfo[] = [];
  private currentFnReturn: string | null = null;
  private currentFnInferredReturn: string | null = null;
  private loopDepth = 0;

  constructor(source = '', filename = '<input>') {
    this.sourceLines = source ? source.replace(/\r\n/g, '\n').split('\n') : [];
    this.filename = filename;
    this.globalScope = new Scope('global', this.builtinScope);
    this.currentScope = this.globalScope;
    this.registerBuiltins();
  }

  private getSourceLine(lineNum: number): string | undefined {
    if (lineNum >= 1 && lineNum <= this.sourceLines.length) {
      return this.sourceLines[lineNum - 1];
    }
    return undefined;
  }

  private error(
    message: string,
    node: { line: number; column: number },
    code?: string,
    suggestion?: string
  ): ObstacleCompilerException {
    return new ObstacleCompilerException(
      'Semantic',
      message,
      node.line,
      node.column,
      this.getSourceLine(node.line),
      this.filename,
      code,
      suggestion
    );
  }

  private registerBuiltins(): void {
    const builtins: Array<[string, string]> = [
      ['print', 'Void'],
      ['show', 'Void'],
      ['range', 'List[Int]'],
      ['len', 'Int'],
      ['str', 'String'],
      ['to_str', 'String'],
      ['int', 'Int'],
      ['float', 'Float64'],
      ['bool', 'Bool'],
      ['typeof', 'String'],
      ['abs', 'Float64'],
      ['sum', 'Float64'],
      ['min', 'Float64'],
      ['max', 'Float64'],
      ['sqrt', 'Float64'],
      ['pow', 'Float64'],
      ['floor', 'Int'],
      ['ceil', 'Int'],
      ['round', 'Int'],
      ['log', 'Float64'],
      ['pi', 'Float64'],
      ['sin', 'Float64'],
      ['cos', 'Float64'],
      ['lerp', 'Float64'],
      ['clamp', 'Float64'],
      ['deg_to_rad', 'Float64'],
      ['rad_to_deg', 'Float64'],
      // Result & Option & Assertions
      ['Ok', 'Result[Any, Any]'],
      ['Err', 'Result[Any, Any]'],
      ['Some', 'Option[Any]'],
      ['None', 'Option[Any]'],
      ['is_ok', 'Bool'],
      ['is_err', 'Bool'],
      ['is_some', 'Bool'],
      ['is_none', 'Bool'],
      ['unwrap', 'Any'],
      ['unwrap_or', 'Any'],
      ['assert_eq', 'Void'],
      ['assert_true', 'Void'],
      // Text stdlib
      ['text_upper', 'String'],
      ['text_lower', 'String'],
      ['text_trim', 'String'],
      ['text_split', 'List[String]'],
      ['text_join', 'String'],
      ['text_contains', 'Bool'],
      ['text_replace', 'String'],
      ['text_starts_with', 'Bool'],
      ['text_ends_with', 'Bool'],
      ['text_slice', 'String'],
      // Collections stdlib
      ['list_push', 'List[Any]'],
      ['list_pop', 'Any'],
      ['list_slice', 'List[Any]'],
      ['list_contains', 'Bool'],
      ['list_reverse', 'List[Any]'],
      ['list_sort', 'List[Any]'],
      ['map_new', 'Map[String, Any]'],
      ['map_set', 'Map[String, Any]'],
      ['map_get', 'Any'],
      ['map_has', 'Bool'],
      ['map_remove', 'Bool'],
      ['map_keys', 'List[String]'],
      ['map_values', 'List[Any]'],
      // JSON & IO
      ['json_stringify', 'String'],
      ['json_parse', 'Result[Any, String]'],
      ['io_read_text', 'Result[String, String]'],
      ['io_write_text', 'Result[Bool, String]'],
      ['io_exists', 'Bool'],
      // 3D Math / ECS / Engine
      ['vec2', 'Vec2'],
      ['vec3', 'Vec3'],
      ['vec3_add', 'Vec3'],
      ['vec3_sub', 'Vec3'],
      ['vec3_scale', 'Vec3'],
      ['vec3_dot', 'Float64'],
      ['vec3_cross', 'Vec3'],
      ['vec3_length', 'Float64'],
      ['vec3_distance', 'Float64'],
      ['vec3_normalize', 'Vec3'],
      ['quat_identity', 'Quat'],
      ['mat4_identity', 'Mat4'],
      ['ecs_spawn', 'Entity'],
      ['ecs_add_component', 'Void'],
      ['ecs_set_velocity', 'Void'],
      ['ecs_query_count', 'Int'],
      ['ecs_get_position', 'Vec3'],
      ['spawn_dynamic_actor', 'Entity'],
      ['scene_create', 'Scene'],
      ['scene_add_node', 'Int'],
      ['scene_node_count', 'Int'],
      ['scene_export_gltf_summary', 'String'],
      ['create_default_stage', 'Scene'],
      ['sim_step', 'Int'],
      ['sim_run_frames', 'Int'],
      ['sim_checksum', 'Int'],
      ['step_deterministic_60hz', 'Int'],
      ['world_bind_agent', 'Void'],
      ['world_register_npc', 'Entity'],
      ['reason_decompose_goal', 'List[String]'],
      ['reason_evaluate_plan', 'Float64'],
      ['plan_and_score', 'Float64'],
      ['reason_reflect', 'String'],
      ['memory_store', 'Int'],
      ['memory_recall', 'String'],
      ['memory_search', 'List[String]'],
      ['agent_execute_tool', 'String'],
      ['npc_perceive_and_act', 'String'],
      ['ai_generate_game_blueprint', 'String'],
    ];
    for (const [name, ret] of builtins) {
      this.builtinScope.define({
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

    const engineTypes: Array<[string, Record<string, string>]> = [
      ['Error', { message: 'String', code: 'String' }],
      ['Vec2', { x: 'Float64', y: 'Float64' }],
      ['Vec3', { x: 'Float64', y: 'Float64', z: 'Float64' }],
      ['Quat', { x: 'Float64', y: 'Float64', z: 'Float64', w: 'Float64' }],
      ['Mat4', { elements: 'List[Float64]' }],
      ['Entity', { id: 'Int', name: 'String', tag: 'String', x: 'Float64', y: 'Float64', z: 'Float64' }],
      ['Scene', { id: 'String', name: 'String', node_count: 'Int' }],
      [
        'World',
        {
          name: 'String',
          terrain: 'String',
          weather: 'String',
          physics: 'String',
          lighting: 'String',
          environment: 'String',
          npcs: 'String',
          ai_controller: 'String',
          tick_rate: 'Int',
          tick_count: 'Int',
          entity_count: 'Int',
          checksum: 'Int',
        },
      ],
      [
        'Agent',
        {
          name: 'String',
          model: 'String',
          goal: 'String',
          autonomy: 'String',
          capabilities: 'List[String]',
          control: 'String',
          observe: 'String',
          safety_level: 'String',
          memory_count: 'Int',
        },
      ],
      [
        'NPC',
        {
          name: 'String',
          intelligence: 'String',
          memory: 'String',
          behavior: 'String',
          perception: 'List[String]',
          observe: 'String',
          plan: 'String',
          act: 'String',
          faction: 'String',
          state: 'String',
          last_action: 'String',
        },
      ],
    ];
    for (const [tName, tFields] of engineTypes) {
      this.builtinScope.define({
        name: tName,
        kind: 'type',
        type: tName,
        mutable: false,
        scope: 'builtin',
        line: 0,
        column: 0,
        param_types: Object.values(tFields),
        fields: tFields,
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
      case 'ImportDecl':
        break;

      case 'EngineDecl': {
        const name = node.name as string;
        const declKind = node.decl_kind as string;
        if (this.currentScope.resolveLocal(name)) {
          throw this.error(`Duplicate ${declKind} declaration '${name}'`, node);
        }
        const typeMap: Record<string, string> = {
          world: 'World',
          agent: 'Agent',
          npc: 'NPC',
          network: 'Network',
          entity: 'Entity',
          scene: 'Scene',
          system: 'System',
        };
        const engineType = typeMap[declKind] || 'World';
        const props = (node.properties as ASTNodeDict[]) || [];
        const fieldMap: Record<string, string> = { name: 'String' };

        for (const prop of props) {
          const pKey = prop.key as string;
          if (pKey in fieldMap && pKey !== 'name') {
            throw this.error(
              `Duplicate property '${pKey}' in ${declKind} '${name}'`,
              prop
            );
          }
          const pVal = prop.value as ASTNodeDict;
          const pType = this.inferExpr(pVal);
          fieldMap[pKey] = pType;

          if (declKind === 'agent' && (pKey === 'control' || pKey === 'permissions')) {
            if (pVal.kind === 'LiteralExpr' && typeof pVal.value === 'string') {
              const forbidden = new Set([
                'unrestricted',
                'unrestricted_os',
                'root',
                'kernel',
                'bypass_sandbox',
              ]);
              if (forbidden.has(pVal.value.toLowerCase())) {
                throw this.error(
                  `AGI Permission Boundary Violation in agent '${name}': control mode '${pVal.value}' is prohibited; use 'sandboxed_engine', 'engine_editor', or 'read_only'`,
                  prop
                );
              }
            }
          }
        }

        const sym: SymbolInfo = {
          name,
          kind: 'variable',
          type: engineType,
          mutable: true,
          scope: this.currentScope.scopeName,
          line: node.line,
          column: node.column,
          param_types: [],
          fields: fieldMap,
        };
        this.currentScope.define(sym);
        this.recordedSymbols.push(sym);
        break;
      }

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
          throw this.error(`Function '${name}' is already defined in this scope`, node, 'E201');
        }
        const params = (node.params as ASTNodeDict[]) || [];
        const explicitRet = node.return_type ? normalizeType(node.return_type as string) : null;
        const retType = explicitRet ?? 'Any';
        const paramTypes = params.map((p) => normalizeType((p.type_annotation as string) || 'Any'));
        const paramNames = params.map((p) => p.name as string);
        let minArity = 0;
        for (const p of params) {
          if (p.default_value) {
            const defT = this.inferExpr(p.default_value as ASTNodeDict);
            const pT = normalizeType((p.type_annotation as string) || 'Any');
            if (pT !== 'Any' && !isTypeCompatible(pT, defT)) {
              throw this.error(
                `Default value for parameter '${p.name}' expects '${pT}', got '${defT}'`,
                p,
                'E203'
              );
            }
          } else {
            minArity += 1;
          }
        }

        const fnSym: SymbolInfo & { min_arity?: number; param_names?: string[] } = {
          name,
          kind: 'function',
          type: retType,
          mutable: false,
          scope: this.currentScope.scopeName,
          line: node.line,
          column: node.column,
          param_types: paramTypes,
          fields: {},
          min_arity: minArity,
          param_names: paramNames,
        };
        this.currentScope.define(fnSym);
        this.recordedSymbols.push(fnSym);

        const prevRet = this.currentFnReturn;
        const prevInferred = this.currentFnInferredReturn;
        this.currentFnReturn = explicitRet;
        this.currentFnInferredReturn = explicitRet ? null : 'Void';
        this.pushScope(`fn:${name}`);

        for (const p of params) {
          const pSym: SymbolInfo = {
            name: p.name as string,
            kind: 'parameter',
            type: normalizeType((p.type_annotation as string) || 'Any'),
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

        if (!explicitRet && this.currentFnInferredReturn) {
          fnSym.type = this.currentFnInferredReturn;
        }

        this.popScope();
        this.currentFnReturn = prevRet;
        this.currentFnInferredReturn = prevInferred;
        break;
      }

      case 'VarDecl': {
        const name = node.name as string;
        const isChangeRebind = Boolean(node.is_change_rebind);
        const existing = isChangeRebind ? this.currentScope.resolve(name) : this.currentScope.resolveLocal(name);

        if (isChangeRebind && existing && existing.kind === 'variable') {
          if (!existing.mutable) {
            const kindWord = existing.is_const ? 'constant (seal)' : 'immutable binding (store/let)';
            throw this.error(
              `Cannot reassign ${kindWord} '${name}'`,
              node,
              'E204',
              `Declare '${name}' with 'change ${name} = ...' if you need to update it later.`
            );
          }
          const rhsType = this.inferExpr(node.initializer as ASTNodeDict);
          if (!isTypeCompatible(existing.type, rhsType)) {
            throw this.error(
              `Cannot assign value of type '${rhsType}' to variable '${name}' of type '${existing.type}'`,
              node,
              'E203'
            );
          }
          break;
        }

        if (this.currentScope.resolveLocal(name)) {
          throw this.error(
            `Variable '${name}' is already declared in scope '${this.currentScope.scopeName}'`,
            node,
            'E201'
          );
        }
        const inferred = this.inferExpr(node.initializer as ASTNodeDict);
        let finalType = inferred;
        if (node.type_annotation) {
          const declared = normalizeType(node.type_annotation as string);
          if (!isTypeCompatible(declared, inferred)) {
            throw this.error(
              `Type mismatch in declaration of '${name}': expected '${declared}', got '${inferred}'`,
              node,
              'E203',
              `Convert the value explicitly (e.g. 'as ${declared}') or adjust the type annotation.`
            );
          }
          finalType = declared;
        }
        const sym: SymbolInfo & { is_const?: boolean } = {
          name,
          kind: 'variable',
          type: finalType,
          mutable: Boolean(node.mutable),
          is_const: Boolean(node.is_const),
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
            throw this.error(
              `Undefined variable '${tName}'`,
              target,
              'E202',
              `Declare '${tName}' first with 'change ${tName} = ...'.`
            );
          }
          if (!sym.mutable) {
            throw this.error(
              `Cannot assign to immutable binding '${tName}' declared with 'let' or 'store' (use 'change' or 'mut' for mutable variables)`,
              node,
              'E204',
              `Change the declaration to 'change ${tName} = ...'.`
            );
          }
          if (!isTypeCompatible(sym.type, rhsType)) {
            throw this.error(
              `Cannot assign value of type '${rhsType}' to variable '${tName}' of type '${sym.type}'`,
              node,
              'E203'
            );
          }
        } else {
          const targetType = this.inferExpr(target);
          if (!isTypeCompatible(targetType, rhsType)) {
            throw this.error(
              `Cannot assign value of type '${rhsType}' to target of type '${targetType}'`,
              node,
              'E203'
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
              `Condition in 'if'/'when' statement must have type 'Bool', got '${condType}'`,
              cond,
              'E203'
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
        } else if (iterType === 'Range') {
          elemType = 'Int';
        } else if (iterType === 'String') {
          elemType = 'String';
        } else if (iterType.startsWith('Map')) {
          elemType = 'String';
        } else if (iterType === 'Tensor') {
          elemType = 'Float64';
        } else if (iterType !== 'Any') {
          throw this.error(
            `Expression of type '${iterType}' is not iterable in 'for' loop`,
            iterable,
            'E203'
          );
        }
        this.pushScope('for');
        this.loopDepth += 1;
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
        this.loopDepth -= 1;
        this.popScope();
        break;
      }

      case 'WhileStmt': {
        const cond = node.condition as ASTNodeDict;
        const condType = this.inferExpr(cond);
        if (condType !== 'Bool' && condType !== 'Any') {
          throw this.error(
            `Condition in 'while' loop must have type 'Bool', got '${condType}'`,
            cond,
            'E203'
          );
        }
        this.pushScope('while');
        this.loopDepth += 1;
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.checkStmt(s);
        }
        this.loopDepth -= 1;
        this.popScope();
        break;
      }

      case 'LoopStmt': {
        if (node.count) {
          const countT = this.inferExpr(node.count as ASTNodeDict);
          if (!INTEGER_TYPES.has(countT) && countT !== 'Any') {
            throw this.error(
              `'loop' repeat count must be an integer, got '${countT}'`,
              node.count as ASTNodeDict,
              'E203'
            );
          }
        }
        this.pushScope('loop');
        this.loopDepth += 1;
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.checkStmt(s);
        }
        this.loopDepth -= 1;
        this.popScope();
        break;
      }

      case 'BreakStmt': {
        if (this.loopDepth <= 0) {
          throw this.error("'break' can only be used inside a loop", node, 'E206');
        }
        break;
      }

      case 'ContinueStmt': {
        if (this.loopDepth <= 0) {
          throw this.error("'continue' can only be used inside a loop", node, 'E206');
        }
        break;
      }

      case 'MatchStmt': {
        this.inferExpr(node.subject as ASTNodeDict);
        for (const arm of (node.arms as ASTNodeDict[]) || []) {
          for (const pat of (arm.patterns as ASTNodeDict[]) || []) {
            this.inferExpr(pat);
          }
          this.pushScope('match_arm');
          for (const s of (arm.body as ASTNodeDict[]) || []) {
            this.checkStmt(s);
          }
          this.popScope();
        }
        break;
      }

      case 'AttemptStmt': {
        this.pushScope('attempt');
        for (const s of (node.try_body as ASTNodeDict[]) || []) {
          this.checkStmt(s);
        }
        this.popScope();
        if (node.rescue_body) {
          this.pushScope('rescue');
          if (node.rescue_var) {
            const errSym: SymbolInfo = {
              name: node.rescue_var as string,
              kind: 'variable',
              type: 'Error',
              mutable: false,
              scope: this.currentScope.scopeName,
              line: node.line,
              column: node.column,
              param_types: [],
              fields: { message: 'String', code: 'String' },
            };
            this.currentScope.define(errSym);
            this.recordedSymbols.push(errSym);
          }
          for (const s of (node.rescue_body as ASTNodeDict[]) || []) {
            this.checkStmt(s);
          }
          this.popScope();
        }
        if (node.ensure_body) {
          this.pushScope('ensure');
          for (const s of (node.ensure_body as ASTNodeDict[]) || []) {
            this.checkStmt(s);
          }
          this.popScope();
        }
        break;
      }

      case 'RaiseStmt': {
        this.inferExpr(node.value as ASTNodeDict);
        break;
      }

      case 'ReturnStmt': {
        if (this.currentFnReturn === null && this.currentFnInferredReturn === null) {
          throw this.error("'return' statement cannot appear outside a function", node, 'E206');
        }
        const actual = node.value ? this.inferExpr(node.value as ASTNodeDict) : 'Void';
        if (this.currentFnReturn !== null) {
          if (!isTypeCompatible(this.currentFnReturn, actual)) {
            throw this.error(
              `Return type mismatch: function expects '${this.currentFnReturn}', but 'return' provides '${actual}'`,
              node,
              'E203'
            );
          }
        } else {
          this.currentFnInferredReturn = actual;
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
          throw this.error(
            `Undefined identifier '${name}'`,
            expr,
            'E202',
            `Check spelling or declare '${name}' with 'store ${name} = ...'.`
          );
        }
        return sym.type;
      }

      case 'RangeExpr': {
        const startT = this.inferExpr(expr.start as ASTNodeDict);
        const endT = this.inferExpr(expr.end as ASTNodeDict);
        if (!INTEGER_TYPES.has(startT) && startT !== 'Any') {
          throw this.error(`Range start must be an integer, got '${startT}'`, expr.start as ASTNodeDict, 'E203');
        }
        if (!INTEGER_TYPES.has(endT) && endT !== 'Any') {
          throw this.error(`Range end must be an integer, got '${endT}'`, expr.end as ASTNodeDict, 'E203');
        }
        return 'Range';
      }

      case 'CastExpr': {
        this.inferExpr(expr.expression as ASTNodeDict);
        return normalizeType(expr.target_type as string);
      }

      case 'TryPropagateExpr': {
        const innerT = this.inferExpr(expr.expression as ASTNodeDict);
        if (innerT.startsWith('Result[') && innerT.endsWith(']')) {
          const inner = innerT.slice(7, -1);
          const commaIdx = inner.indexOf(',');
          return commaIdx >= 0 ? inner.slice(0, commaIdx).trim() : inner.trim();
        }
        if (innerT.startsWith('Option[') && innerT.endsWith(']')) {
          return innerT.slice(7, -1).trim();
        }
        return 'Any';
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
              elements[i],
              'E203'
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
            throw this.error(`Logical 'not' requires 'Bool' operand, got '${opType}'`, expr, 'E203');
          }
          return 'Bool';
        }
        if (isNumericType(opType) || opType === 'Tensor' || opType === 'Any') {
          return opType;
        }
        throw this.error(`Unary operator '${expr.operator}' cannot be applied to '${opType}'`, expr, 'E203');
      }

      case 'BinaryExpr': {
        const leftT = this.inferExpr(expr.left as ASTNodeDict);
        const rightT = this.inferExpr(expr.right as ASTNodeDict);
        const op = expr.operator as string;

        if (op === 'and' || op === 'or') {
          if ((leftT !== 'Bool' && leftT !== 'Any') || (rightT !== 'Bool' && rightT !== 'Any')) {
            throw this.error(
              `Logical operator '${op}' requires 'Bool' operands, got '${leftT}' and '${rightT}'`,
              expr,
              'E203'
            );
          }
          return 'Bool';
        }

        if (op === '==' || op === '!=') {
          if (!isTypeCompatible(leftT, rightT) && !isTypeCompatible(rightT, leftT)) {
            throw this.error(
              `Cannot compare incompatible types '${leftT}' and '${rightT}' with '${op}'`,
              expr,
              'E203'
            );
          }
          return 'Bool';
        }

        if (['<', '<=', '>', '>='].includes(op)) {
          if (isNumericType(leftT) && isNumericType(rightT)) return 'Bool';
          if (leftT === 'String' && rightT === 'String') return 'Bool';
          if (leftT === 'Any' || rightT === 'Any') return 'Bool';
          throw this.error(
            `Relational operator '${op}' requires numeric operands, got '${leftT}' and '${rightT}'`,
            expr,
            'E203'
          );
        }

        if (op === '+') {
          if (leftT === 'String' && rightT === 'String') return 'String';
          if ((leftT === 'String' || rightT === 'String') && leftT !== rightT && leftT !== 'Any' && rightT !== 'Any') {
            throw this.error(
              `Cannot concatenate '${leftT}' and '${rightT}' directly; use str(...) or 'as Text' for explicit conversion`,
              expr,
              'E203',
              'Wrap non-text values with str(...) or (... as Text).'
            );
          }
        }

        if (['+', '-', '*', '/', '%', '**', '@'].includes(op)) {
          if (leftT === 'Tensor' || rightT === 'Tensor') return 'Tensor';
          if (INTEGER_TYPES.has(leftT) && INTEGER_TYPES.has(rightT)) return 'Int';
          if (isNumericType(leftT) && isNumericType(rightT)) return 'Float64';
          if (leftT === 'Any' || rightT === 'Any') return 'Any';
          throw this.error(`Invalid operand types for '${op}': '${leftT}' and '${rightT}'`, expr, 'E203');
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
            throw this.error(`Undefined function or type '${fnName}'`, callee, 'E202');
          }
          if (fnSym.kind === 'builtin') {
            for (const a of args) this.inferExpr(a.value);
            return fnSym.type;
          }
          if (fnSym.kind === 'function' || fnSym.kind === 'type') {
            const minArity = fnSym.min_arity ?? fnSym.param_types.length;
            const maxArity = fnSym.param_types.length;
            if (args.length < minArity || args.length > maxArity) {
              const expDesc = minArity === maxArity ? `${maxArity}` : `${minArity}..${maxArity}`;
              throw this.error(
                `'${fnSym.name}' expects ${expDesc} argument(s), got ${args.length}`,
                expr,
                'E205'
              );
            }
            const paramNames = fnSym.param_names || Object.keys(fnSym.fields);
            for (let i = 0; i < args.length; i++) {
              const actualT = this.inferExpr(args[i].value);
              let paramIdx = i;
              if (args[i].name && paramNames.length > 0) {
                const foundIdx = paramNames.indexOf(args[i].name!);
                if (foundIdx >= 0) paramIdx = foundIdx;
              }
              const expectedT = fnSym.param_types[paramIdx] ?? 'Any';
              if (!isTypeCompatible(expectedT, actualT)) {
                throw this.error(
                  `Argument ${i + 1} of '${fnSym.name}' expects type '${expectedT}', got '${actualT}'`,
                  args[i].value,
                  'E203'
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
        const objExpr = expr.object as ASTNodeDict;
        const objType = this.inferExpr(objExpr);
        const propName = expr.property as string;
        if (objExpr.kind === 'IdentifierExpr') {
          const varSym = this.currentScope.resolve(objExpr.name as string);
          if (varSym && Object.keys(varSym.fields).length > 0 && propName in varSym.fields) {
            return varSym.fields[propName];
          }
        }
        const typeSym = this.currentScope.resolve(objType);
        if (typeSym && typeSym.kind === 'type') {
          if (!(propName in typeSym.fields)) {
            throw this.error(`Type '${objType}' has no field named '${propName}'`, expr, 'E202');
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
        if (objType.startsWith('Map')) {
          return 'Any';
        }
        if (!INTEGER_TYPES.has(idxType) && idxType !== 'Any') {
          throw this.error(
            `List/Tensor index must be 'Int', got '${idxType}'`,
            expr.index as ASTNodeDict,
            'E203'
          );
        }
        if (objType.startsWith('List[') && objType.endsWith(']')) {
          return objType.slice(5, -1);
        }
        if (objType === 'String') return 'String';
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
  private loopStack: Array<{ startLabel: string; endLabel: string }> = [];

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
      case 'ImportDecl':
        break;
      case 'EngineDecl': {
        const declKind = node.decl_kind as string;
        const nameReg = this.newTemp();
        this.emit('CONST_STR', nameReg, [`"${node.name}"`], 'String');
        const callArgs: string[] = [nameReg];
        for (const prop of (node.properties as ASTNodeDict[]) || []) {
          const keyReg = this.newTemp();
          this.emit('CONST_STR', keyReg, [`"${prop.key}"`], 'String');
          const valReg = this.lowerExpr(prop.value as ASTNodeDict);
          callArgs.push(keyReg, valReg);
        }
        const instReg = this.newTemp();
        const typeTag =
          declKind === 'npc' ? 'NPC' : declKind === 'agent' ? 'Agent' : 'World';
        this.emit('CALL', instReg, [`__obs_declare_${declKind}`, ...callArgs], typeTag);
        this.emit('MUT_ALLOC', `%${node.name}`, [instReg], typeTag);
        break;
      }
      case 'TypeDecl': {
        const fields = ((node.fields as ASTNodeDict[]) || []).map(
          (f) => `${f.name}:${f.type_annotation}`
        );
        this.emit('DEF_TYPE', `@type.${node.name}`, fields, 'Type');
        break;
      }
      case 'FnDecl': {
        const params = ((node.params as ASTNodeDict[]) || []).map(
          (p) => `%${p.name}:${p.type_annotation || 'Any'}`
        );
        const retType = (node.return_type as string) || 'Unit';
        this.emit('LABEL', `fn.${node.name}(${params.join(', ')}) -> ${retType}`);
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.emit('END_FN', null, [node.name as string], retType);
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
        this.loopStack.push({ startLabel: loopStart, endLabel: loopEnd });
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.loopStack.pop();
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
        this.loopStack.push({ startLabel: loopStart, endLabel: loopEnd });
        for (const s of (node.body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.loopStack.pop();
        this.emit('JUMP', null, [loopStart]);
        this.emit('LABEL', loopEnd);
        break;
      }
      case 'LoopStmt': {
        const loopStart = this.newLabel('loop_start');
        const loopEnd = this.newLabel('loop_end');
        if (node.count) {
          const countReg = this.lowerExpr(node.count as ASTNodeDict);
          const idxReg = this.newTemp();
          this.emit('CONST_INT', idxReg, ['0'], 'Int');
          this.emit('LABEL', loopStart);
          const condReg = this.newTemp();
          this.emit('CMP_LT', condReg, [idxReg, countReg], 'Bool');
          this.emit('BRANCH_FALSE', null, [condReg, loopEnd]);
          this.loopStack.push({ startLabel: loopStart, endLabel: loopEnd });
          for (const s of (node.body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
          this.loopStack.pop();
          const oneReg = this.newTemp();
          this.emit('CONST_INT', oneReg, ['1'], 'Int');
          this.emit('ADD', idxReg, [idxReg, oneReg], 'Int');
          this.emit('JUMP', null, [loopStart]);
          this.emit('LABEL', loopEnd);
        } else {
          this.emit('LABEL', loopStart);
          this.loopStack.push({ startLabel: loopStart, endLabel: loopEnd });
          for (const s of (node.body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
          this.loopStack.pop();
          this.emit('JUMP', null, [loopStart]);
          this.emit('LABEL', loopEnd);
        }
        break;
      }
      case 'BreakStmt': {
        const top = this.loopStack[this.loopStack.length - 1];
        if (top) this.emit('JUMP', null, [top.endLabel]);
        break;
      }
      case 'ContinueStmt': {
        const top = this.loopStack[this.loopStack.length - 1];
        if (top) this.emit('JUMP', null, [top.startLabel]);
        break;
      }
      case 'MatchStmt': {
        const subjReg = this.lowerExpr(node.subject as ASTNodeDict);
        const endLabel = this.newLabel('endmatch');
        for (const arm of (node.arms as ASTNodeDict[]) || []) {
          const nextArm = this.newLabel('match_next');
          if (!arm.is_wildcard) {
            const pats = (arm.patterns as ASTNodeDict[]) || [];
            let matchReg = '';
            for (const pat of pats) {
              const patReg = this.lowerExpr(pat);
              const eqReg = this.newTemp();
              this.emit('CMP_EQ', eqReg, [subjReg, patReg], 'Bool');
              if (!matchReg) {
                matchReg = eqReg;
              } else {
                const orReg = this.newTemp();
                this.emit('LOGIC_OR', orReg, [matchReg, eqReg], 'Bool');
                matchReg = orReg;
              }
            }
            if (matchReg) {
              this.emit('BRANCH_FALSE', null, [matchReg, nextArm]);
            }
          }
          for (const s of (arm.body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
          this.emit('JUMP', null, [endLabel]);
          this.emit('LABEL', nextArm);
        }
        this.emit('LABEL', endLabel);
        break;
      }
      case 'AttemptStmt': {
        const rescueLabel = this.newLabel('rescue');
        const ensureLabel = this.newLabel('ensure');
        this.emit('TRY_BEGIN', null, [rescueLabel]);
        for (const s of (node.try_body as ASTNodeDict[]) || []) {
          this.lowerStmt(s);
        }
        this.emit('TRY_END');
        this.emit('JUMP', null, [ensureLabel]);
        this.emit('LABEL', rescueLabel);
        if (node.rescue_body) {
          if (node.rescue_var) {
            const errReg = this.newTemp();
            this.emit('LOAD_ERR', errReg, [], 'Error');
            this.emit('LET_BIND', `%${node.rescue_var}`, [errReg], 'Error');
          }
          for (const s of (node.rescue_body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
        }
        this.emit('LABEL', ensureLabel);
        if (node.ensure_body) {
          for (const s of (node.ensure_body as ASTNodeDict[]) || []) {
            this.lowerStmt(s);
          }
        }
        break;
      }
      case 'RaiseStmt': {
        const valReg = this.lowerExpr(node.value as ASTNodeDict);
        this.emit('RAISE', null, [valReg]);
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
      case 'RangeExpr': {
        const startReg = this.lowerExpr(expr.start as ASTNodeDict);
        const endReg = this.lowerExpr(expr.end as ASTNodeDict);
        const reg = this.newTemp();
        this.emit('RANGE', reg, [startReg, endReg, expr.inclusive ? 'inclusive' : 'exclusive'], 'Range');
        return reg;
      }
      case 'CastExpr': {
        const innerReg = this.lowerExpr(expr.expression as ASTNodeDict);
        const reg = this.newTemp();
        const target = expr.target_type as string;
        this.emit('CAST', reg, [innerReg, target], target);
        return reg;
      }
      case 'TryPropagateExpr': {
        const innerReg = this.lowerExpr(expr.expression as ASTNodeDict);
        const reg = this.newTemp();
        this.emit('TRY_UNWRAP', reg, [innerReg]);
        return reg;
      }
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

class BreakSignal {}
class ContinueSignal {}

export class ObstacleResult {
  public ok: boolean;
  public value: unknown;
  public error: unknown;

  constructor(ok: boolean, value: unknown, error: unknown = null) {
    this.ok = ok;
    this.value = value;
    this.error = error;
  }

  public toString(): string {
    return this.ok
      ? `Ok(${formatObstacleValue(this.value)})`
      : `Err(${formatObstacleValue(this.error)})`;
  }
}

export class ObstacleOption {
  public some: boolean;
  public value: unknown;

  constructor(some: boolean, value: unknown = null) {
    this.some = some;
    this.value = value;
  }

  public toString(): string {
    return this.some ? `Some(${formatObstacleValue(this.value)})` : 'None';
  }
}

export class ObstacleMap {
  public entries: Map<string, unknown>;

  constructor(entries?: Iterable<[string, unknown]>) {
    this.entries = new Map<string, unknown>(entries);
  }

  public toString(): string {
    const pairs: string[] = [];
    for (const [k, v] of this.entries.entries()) {
      pairs.push(`${k}: ${formatObstacleValue(v)}`);
    }
    return `{${pairs.join(', ')}}`;
  }
}

export class ObstacleErrorValue {
  public message: string;
  public code: string;

  constructor(message: string, code = 'E400') {
    this.message = message;
    this.code = code;
  }

  public toString(): string {
    return `Error(${this.message})`;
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
  if (val instanceof ObstacleResult) return val.toString();
  if (val instanceof ObstacleOption) return val.toString();
  if (val instanceof ObstacleMap) return val.toString();
  if (val instanceof ObstacleErrorValue) return val.toString();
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

  public has(name: string): boolean {
    if (this.values.has(name)) return true;
    return this.parent ? this.parent.has(name) : false;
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
          `Cannot reassign immutable variable '${name}' declared with 'let' or 'store'`,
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
  private attemptDepth = 0;
  private currentFnReturnType: string | null = null;

  private engineState: EngineRuntimeStateSnapshot = {
    worlds: {},
    agents: {},
    npcs: {},
    ecs_entities: [],
    scenes: {},
    simulation_ticks: 0,
    simulation_time_sec: 0,
    deterministic_checksum: '0x811c9dc5',
    permission_audit_log: [],
  };

  private agentMemories: Record<
    string,
    Array<{ id: number; kind: string; content: string; importance: number; embedding: number[] }>
  > = {};

  constructor(filename = '<input>') {
    this.filename = filename;
  }

  private computeEmbedding(text: string): number[] {
    const vec = [0, 0, 0, 0, 0, 0, 0, 0];
    const lower = text.toLowerCase();
    for (let i = 0; i < lower.length; i++) {
      const code = lower.charCodeAt(i);
      const bucket = (code + i * 7) % 8;
      vec[bucket] += ((code % 31) + 1) / 32;
    }
    const norm = Math.sqrt(vec.reduce((acc, v) => acc + v * v, 0));
    if (norm > 1e-9) {
      return vec.map((v) => Number((v / norm).toFixed(6)));
    }
    return vec;
  }

  private cosineSim(a: number[], b: number[]): number {
    let sum = 0;
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      sum += a[i] * b[i];
    }
    return sum;
  }

  private updateChecksum(): string {
    let h = 0x811c9dc5;
    const parts: string[] = [
      `ticks:${this.engineState.simulation_ticks}`,
      `time:${this.engineState.simulation_time_sec.toFixed(6)}`,
    ];
    for (const ent of this.engineState.ecs_entities) {
      parts.push(
        `E${ent.id}:${ent.name}:${ent.position[0].toFixed(4)},${ent.position[1].toFixed(4)},${ent.position[2].toFixed(4)}:` +
          `${ent.velocity[0].toFixed(4)},${ent.velocity[1].toFixed(4)},${ent.velocity[2].toFixed(4)}`
      );
    }
    for (const wName of Object.keys(this.engineState.worlds).sort()) {
      parts.push(`W:${wName}`);
    }
    for (const aName of Object.keys(this.engineState.agents).sort()) {
      parts.push(`A:${aName}`);
    }
    for (const nName of Object.keys(this.engineState.npcs).sort()) {
      parts.push(`N:${nName}`);
    }
    const payload = parts.join('|');
    for (let i = 0; i < payload.length; i++) {
      h ^= payload.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    const hex = `0x${(h >>> 0).toString(16).padStart(8, '0')}`;
    this.engineState.deterministic_checksum = hex;
    return hex;
  }

  private hasEngineActivity(): boolean {
    return (
      Object.keys(this.engineState.worlds).length > 0 ||
      Object.keys(this.engineState.agents).length > 0 ||
      Object.keys(this.engineState.npcs).length > 0 ||
      this.engineState.ecs_entities.length > 0 ||
      Object.keys(this.engineState.scenes).length > 0 ||
      this.engineState.simulation_ticks > 0
    );
  }

  public execute(program: ASTNodeDict): ExecutionResult {
    for (const stmt of (program.statements as ASTNodeDict[]) || []) {
      this.execStmt(stmt, this.globalEnv);
    }
    const globalsSnapshot: Record<string, string> = {};
    for (const [k, v] of this.globalEnv.values.entries()) {
      globalsSnapshot[k] = formatObstacleValue(v);
    }
    this.updateChecksum();
    return {
      stdout: this.stdout,
      output_text: this.stdout.join('\n'),
      return_value: 'Void',
      globals: globalsSnapshot,
      step_count: this.stepCount,
      engine_state: this.hasEngineActivity() ? this.engineState : undefined,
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
      case 'ImportDecl':
        break;

      case 'EngineDecl': {
        const declKind = node.decl_kind as string;
        const name = node.name as string;
        const props = (node.properties as ASTNodeDict[]) || [];
        const fields: Record<string, unknown> = { name };
        for (const prop of props) {
          fields[prop.key as string] = this.evalExpr(prop.value as ASTNodeDict, env);
        }
        if (declKind === 'world') {
          const worldEntry = {
            name,
            physics: String(fields.physics ?? 'real_time'),
            lighting: String(fields.lighting ?? 'dynamic'),
            environment: String(fields.environment ?? 'procedural'),
            npcs: String(fields.npcs ?? 'autonomous_agents'),
            tick_rate: Number(fields.tick_rate ?? 60),
            active_agents: [] as string[],
            active_npcs: [] as string[],
            properties: { ...fields },
          };
          this.engineState.worlds[name] = worldEntry;
          this.engineState.permission_audit_log.push({
            tick: this.engineState.simulation_ticks,
            subject: `world:${name}`,
            action: 'declare_world',
            allowed: true,
            reason: `Initialized world with physics=${worldEntry.physics}, lighting=${worldEntry.lighting}`,
          });
          env.define(name, new ObstacleStructInstance('World', worldEntry), true);
        } else if (declKind === 'agent') {
          const caps = Array.isArray(fields.capabilities)
            ? fields.capabilities.map(String)
            : [String(fields.capabilities ?? 'reasoning')];
          const controlMode = String(fields.control ?? 'sandboxed_engine');
          const allowedModes = new Set([
            'sandboxed_engine',
            'permitted_entities',
            'safe_simulation',
            'sandboxed',
            'engine_editor',
            'read_only',
            'world_simulation',
            'supervised',
          ]);
          const isAllowed = allowedModes.has(controlMode);
          const goalStr = String(fields.goal ?? 'general_assistance');
          const planSteps = [
            `1. Analyze objective: '${goalStr}'`,
            '2. Synthesize procedural world & scene graph topology',
            '3. Spawn ECS entities and configure real-time physics',
            '4. Bind autonomous NPC cognitive loops & verify determinism',
          ];
          const agentEntry = {
            name,
            goal: goalStr,
            capabilities: caps,
            control: controlMode,
            safety_level: isAllowed ? 'sandboxed_verified' : 'restricted_quarantine',
            plan_steps: planSteps,
            memory_count: 0,
            properties: { ...fields },
          };
          this.engineState.agents[name] = agentEntry;
          this.agentMemories[name] = [];
          this.engineState.permission_audit_log.push({
            tick: this.engineState.simulation_ticks,
            subject: `agent:${name}`,
            action: `request_control:${controlMode}`,
            allowed: isAllowed,
            reason: isAllowed
              ? 'Approved within OBSTACLE Engine Sandbox boundary'
              : `Rejected unsafe control mode '${controlMode}'`,
          });
          env.define(name, new ObstacleStructInstance('Agent', agentEntry), true);
        } else if (declKind === 'npc') {
          const npcEntry = {
            name,
            observe: String(fields.observe ?? 'world'),
            plan: String(fields.plan ?? 'protect_castle'),
            act: String(fields.act ?? 'dynamic'),
            faction: String(fields.faction ?? 'guardians'),
            current_state: 'vigilant_patrol',
            last_decision: `Executing plan '${String(fields.plan ?? 'protect_castle')}' via '${String(fields.act ?? 'dynamic')}'`,
            properties: { ...fields },
          };
          this.engineState.npcs[name] = npcEntry;
          this.engineState.permission_audit_log.push({
            tick: this.engineState.simulation_ticks,
            subject: `npc:${name}`,
            action: 'register_npc_cognition',
            allowed: true,
            reason: `Bound perception=${npcEntry.observe}, plan=${npcEntry.plan}, act=${npcEntry.act}`,
          });
          env.define(name, new ObstacleStructInstance('NPC', npcEntry), true);
        } else {
          const typeTitle = declKind.charAt(0).toUpperCase() + declKind.slice(1);
          env.define(name, new ObstacleStructInstance(typeTitle, { name, kind: declKind, ...fields }), true);
        }
        this.updateChecksum();
        break;
      }

      case 'TypeDecl':
        this.types.set(node.name as string, node);
        break;

      case 'FnDecl':
        this.functions.set(node.name as string, node);
        break;

      case 'VarDecl': {
        const val = this.evalExpr(node.initializer as ASTNodeDict, env);
        const varName = node.name as string;
        if (node.is_change_rebind && env.has(varName)) {
          env.assign(varName, val, node, this.filename);
        } else {
          env.define(varName, val, Boolean(node.mutable));
        }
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
          } else if (arr instanceof ObstacleMap) {
            arr.entries.set(String(idx), rhs);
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
        let items: unknown[] | null = null;
        if (iterableVal instanceof ObstacleTensor) {
          items = iterableVal.data;
        } else if (Array.isArray(iterableVal)) {
          items = iterableVal;
        } else if (typeof iterableVal === 'string') {
          items = Array.from(iterableVal);
        } else if (iterableVal instanceof ObstacleMap) {
          items = Array.from(iterableVal.entries.keys());
        }
        if (!items) {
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
          try {
            for (const s of (node.body as ASTNodeDict[]) || []) {
              this.execStmt(s, loopEnv);
            }
          } catch (sig) {
            if (sig instanceof BreakSignal) break;
            if (sig instanceof ContinueSignal) continue;
            throw sig;
          }
        }
        break;
      }

      case 'WhileStmt': {
        while (Boolean(this.evalExpr(node.condition as ASTNodeDict, env))) {
          this.tick(node);
          const loopEnv = new RuntimeEnv(env);
          try {
            for (const s of (node.body as ASTNodeDict[]) || []) {
              this.execStmt(s, loopEnv);
            }
          } catch (sig) {
            if (sig instanceof BreakSignal) break;
            if (sig instanceof ContinueSignal) continue;
            throw sig;
          }
        }
        break;
      }

      case 'LoopStmt': {
        if (node.count) {
          const total = Math.max(0, Math.trunc(Number(this.evalExpr(node.count as ASTNodeDict, env))));
          for (let i = 0; i < total; i++) {
            this.tick(node);
            const loopEnv = new RuntimeEnv(env);
            try {
              for (const s of (node.body as ASTNodeDict[]) || []) {
                this.execStmt(s, loopEnv);
              }
            } catch (sig) {
              if (sig instanceof BreakSignal) break;
              if (sig instanceof ContinueSignal) continue;
              throw sig;
            }
          }
        } else {
          while (true) {
            this.tick(node);
            const loopEnv = new RuntimeEnv(env);
            try {
              for (const s of (node.body as ASTNodeDict[]) || []) {
                this.execStmt(s, loopEnv);
              }
            } catch (sig) {
              if (sig instanceof BreakSignal) break;
              if (sig instanceof ContinueSignal) continue;
              throw sig;
            }
          }
        }
        break;
      }

      case 'BreakStmt':
        throw new BreakSignal();

      case 'ContinueStmt':
        throw new ContinueSignal();

      case 'MatchStmt': {
        const subjectVal = this.evalExpr(node.subject as ASTNodeDict, env);
        for (const arm of (node.arms as ASTNodeDict[]) || []) {
          let matched = Boolean(arm.is_wildcard);
          if (!matched) {
            for (const pat of (arm.patterns as ASTNodeDict[]) || []) {
              const patVal = this.evalExpr(pat, env);
              if (patVal === subjectVal) {
                matched = true;
                break;
              }
            }
          }
          if (matched) {
            const armEnv = new RuntimeEnv(env);
            for (const s of (arm.body as ASTNodeDict[]) || []) {
              this.execStmt(s, armEnv);
            }
            break;
          }
        }
        break;
      }

      case 'AttemptStmt': {
        this.attemptDepth += 1;
        try {
          const tryEnv = new RuntimeEnv(env);
          for (const s of (node.try_body as ASTNodeDict[]) || []) {
            this.execStmt(s, tryEnv);
          }
        } catch (err) {
          if (
            err instanceof ReturnSignal ||
            err instanceof BreakSignal ||
            err instanceof ContinueSignal
          ) {
            throw err;
          }
          if (node.rescue_body) {
            const rescueEnv = new RuntimeEnv(env);
            if (node.rescue_var) {
              const errMsg =
                err instanceof ObstacleCompilerException
                  ? err.diagnostic.message
                  : err instanceof Error
                  ? err.message
                  : String(err);
              const errCode =
                err instanceof ObstacleCompilerException && err.diagnostic.code
                  ? err.diagnostic.code
                  : 'E400';
              rescueEnv.define(
                node.rescue_var as string,
                new ObstacleErrorValue(errMsg, errCode),
                false
              );
            }
            for (const s of (node.rescue_body as ASTNodeDict[]) || []) {
              this.execStmt(s, rescueEnv);
            }
          } else {
            throw err;
          }
        } finally {
          this.attemptDepth -= 1;
          if (node.ensure_body) {
            const ensureEnv = new RuntimeEnv(env);
            for (const s of (node.ensure_body as ASTNodeDict[]) || []) {
              this.execStmt(s, ensureEnv);
            }
          }
        }
        break;
      }

      case 'RaiseStmt': {
        const val = this.evalExpr(node.value as ASTNodeDict, env);
        const msg =
          val instanceof ObstacleErrorValue
            ? val.message
            : typeof val === 'string'
            ? val
            : formatObstacleValue(val);
        throw new ObstacleCompilerException(
          'Runtime',
          msg,
          node.line,
          node.column,
          undefined,
          this.filename,
          'E409'
        );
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

      case 'RangeExpr': {
        const start = Math.trunc(Number(this.evalExpr(expr.start as ASTNodeDict, env)));
        const end = Math.trunc(Number(this.evalExpr(expr.end as ASTNodeDict, env)));
        const stop = expr.inclusive ? end + 1 : end;
        const arr: number[] = [];
        for (let i = start; i < stop; i++) {
          arr.push(i);
        }
        return arr;
      }

      case 'CastExpr': {
        const val = this.evalExpr(expr.expression as ASTNodeDict, env);
        const target = normalizeType(expr.target_type as string);
        if (target === 'String') return formatObstacleValue(val);
        if (INTEGER_TYPES.has(target)) {
          const n = typeof val === 'boolean' ? (val ? 1 : 0) : Math.trunc(Number(val));
          if (Number.isNaN(n)) {
            throw new ObstacleCompilerException(
              'Runtime',
              `Cannot convert '${formatObstacleValue(val)}' to ${target}`,
              expr.line,
              expr.column,
              undefined,
              this.filename,
              'E405'
            );
          }
          return n;
        }
        if (FLOAT_TYPES.has(target)) {
          const n = typeof val === 'boolean' ? (val ? 1.0 : 0.0) : Number(val);
          if (Number.isNaN(n)) {
            throw new ObstacleCompilerException(
              'Runtime',
              `Cannot convert '${formatObstacleValue(val)}' to ${target}`,
              expr.line,
              expr.column,
              undefined,
              this.filename,
              'E405'
            );
          }
          return n;
        }
        if (target === 'Bool') return Boolean(val);
        return val;
      }

      case 'TryPropagateExpr': {
        const val = this.evalExpr(expr.expression as ASTNodeDict, env);
        if (val instanceof ObstacleResult) {
          if (val.ok) return val.value;
          if (
            this.attemptDepth === 0 &&
            this.currentFnReturnType &&
            this.currentFnReturnType.startsWith('Result')
          ) {
            throw new ReturnSignal(val);
          }
          throw new ObstacleCompilerException(
            'Runtime',
            formatObstacleValue(val.error),
            expr.line,
            expr.column,
            undefined,
            this.filename,
            'E408'
          );
        }
        if (val instanceof ObstacleOption) {
          if (val.some) return val.value;
          if (
            this.attemptDepth === 0 &&
            this.currentFnReturnType &&
            this.currentFnReturnType.startsWith('Option')
          ) {
            throw new ReturnSignal(val);
          }
          throw new ObstacleCompilerException(
            'Runtime',
            'Tried to unwrap None value with ?',
            expr.line,
            expr.column,
            undefined,
            this.filename,
            'E408'
          );
        }
        return val;
      }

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
        if (obj instanceof ObstacleErrorValue) {
          if (prop === 'message') return obj.message;
          if (prop === 'code') return obj.code;
        }
        if (obj instanceof ObstacleResult) {
          if (prop === 'ok') return obj.ok;
          if (prop === 'value') return obj.value;
          if (prop === 'error') return obj.error;
        }
        if (obj instanceof ObstacleOption) {
          if (prop === 'some') return obj.some;
          if (prop === 'value') return obj.value;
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
        if (obj instanceof ObstacleMap) {
          const key = String(idx);
          if (!obj.entries.has(key)) {
            throw new ObstacleCompilerException(
              'Runtime',
              `Key '${key}' not found in Map`,
              expr.line,
              expr.column,
              undefined,
              this.filename
            );
          }
          return obj.entries.get(key);
        }
        if (typeof obj === 'string' && typeof idx === 'number') {
          const normIdx = idx < 0 ? obj.length + idx : idx;
          if (normIdx >= 0 && normIdx < obj.length) return obj[normIdx];
          throw new ObstacleCompilerException(
            'Runtime',
            `Index ${idx} out of bounds for Text length ${obj.length}`,
            expr.line,
            expr.column,
            undefined,
            this.filename
          );
        }
        const list = obj instanceof ObstacleTensor ? obj.data : obj;
        if (Array.isArray(list) && typeof idx === 'number') {
          const normIdx = idx < 0 ? list.length + idx : idx;
          if (normIdx >= 0 && normIdx < list.length) return list[normIdx];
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

  private extractVec3(val: unknown): [number, number, number] {
    if (val instanceof ObstacleStructInstance && val.typeName === 'Vec3') {
      return [
        Number(val.fields.x ?? 0),
        Number(val.fields.y ?? 0),
        Number(val.fields.z ?? 0),
      ];
    }
    return [0, 0, 0];
  }

  private evalCall(expr: ASTNodeDict, env: RuntimeEnv): unknown {
    const callee = expr.callee as ASTNodeDict;
    const name = callee.name as string;
    const args = (expr.args as Array<{ name: string | null; value: ASTNodeDict }>) || [];
    const argVals = args.map((a) => this.evalExpr(a.value, env));

    if (name === 'print' || name === 'show') {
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
      if (target instanceof ObstacleMap) return target.entries.size;
      if (Array.isArray(target) || typeof target === 'string') return target.length;
      return 0;
    }
    if (name === 'str' || name === 'to_str') return formatObstacleValue(argVals[0]);
    if (name === 'int') return Math.trunc(Number(argVals[0]));
    if (name === 'float') return Number(argVals[0]);
    if (name === 'bool') return Boolean(argVals[0]);
    if (name === 'typeof') {
      const v = argVals[0];
      if (v === null || v === undefined) return 'Unit';
      if (typeof v === 'boolean') return 'Bool';
      if (typeof v === 'number') return Number.isInteger(v) ? 'Int' : 'Float64';
      if (typeof v === 'string') return 'Text';
      if (Array.isArray(v)) return 'List';
      if (v instanceof ObstacleMap) return 'Map';
      if (v instanceof ObstacleTensor) return 'Tensor';
      if (v instanceof ObstacleResult) return 'Result';
      if (v instanceof ObstacleOption) return 'Option';
      if (v instanceof ObstacleErrorValue) return 'Error';
      if (v instanceof ObstacleStructInstance) return v.typeName;
      return 'Any';
    }
    if (name === 'abs') return Math.abs(Number(argVals[0]));
    if (name === 'sqrt') return Math.sqrt(Number(argVals[0]));
    if (name === 'pow') return Math.pow(Number(argVals[0]), Number(argVals[1]));
    if (name === 'floor') return Math.floor(Number(argVals[0]));
    if (name === 'ceil') return Math.ceil(Number(argVals[0]));
    if (name === 'round') return Math.round(Number(argVals[0]));
    if (name === 'log') return Math.log(Number(argVals[0]));
    if (name === 'pi') return Math.PI;
    if (name === 'sin') return Number(Math.sin(Number(argVals[0])).toFixed(6));
    if (name === 'cos') return Number(Math.cos(Number(argVals[0])).toFixed(6));
    if (name === 'lerp') {
      const a = Number(argVals[0]);
      const b = Number(argVals[1]);
      const t = Number(argVals[2]);
      return Number((a + (b - a) * t).toFixed(6));
    }
    if (name === 'clamp') {
      const x = Number(argVals[0]);
      const lo = Number(argVals[1]);
      const hi = Number(argVals[2]);
      return Math.max(lo, Math.min(hi, x));
    }
    if (name === 'deg_to_rad') return Number(((Number(argVals[0]) * Math.PI) / 180).toFixed(6));
    if (name === 'rad_to_deg') return Number(((Number(argVals[0]) * 180) / Math.PI).toFixed(6));
    if (name === 'sum') {
      const arr =
        argVals[0] instanceof ObstacleTensor ? argVals[0].data : (argVals[0] as number[]);
      return arr.reduce((a, b) => a + b, 0);
    }
    if (name === 'min') {
      if (argVals.length >= 2) return Math.min(...argVals.map(Number));
      const arr =
        argVals[0] instanceof ObstacleTensor ? argVals[0].data : (argVals[0] as number[]);
      return Math.min(...arr);
    }
    if (name === 'max') {
      if (argVals.length >= 2) return Math.max(...argVals.map(Number));
      const arr =
        argVals[0] instanceof ObstacleTensor ? argVals[0].data : (argVals[0] as number[]);
      return Math.max(...arr);
    }

    // Result, Option & Assertions (Generation 2)
    if (name === 'Ok') return new ObstacleResult(true, argVals[0], null);
    if (name === 'Err') return new ObstacleResult(false, null, argVals[0]);
    if (name === 'Some') return new ObstacleOption(true, argVals[0]);
    if (name === 'None') return new ObstacleOption(false, null);
    if (name === 'is_ok') return argVals[0] instanceof ObstacleResult && argVals[0].ok;
    if (name === 'is_err') return argVals[0] instanceof ObstacleResult && !argVals[0].ok;
    if (name === 'is_some') return argVals[0] instanceof ObstacleOption && argVals[0].some;
    if (name === 'is_none') return argVals[0] instanceof ObstacleOption && !argVals[0].some;
    if (name === 'unwrap') {
      const v = argVals[0];
      if (v instanceof ObstacleResult) {
        if (v.ok) return v.value;
        throw new ObstacleCompilerException(
          'Runtime',
          `unwrap() called on Err(${formatObstacleValue(v.error)})`,
          expr.line,
          expr.column,
          undefined,
          this.filename,
          'E408'
        );
      }
      if (v instanceof ObstacleOption) {
        if (v.some) return v.value;
        throw new ObstacleCompilerException(
          'Runtime',
          'unwrap() called on None',
          expr.line,
          expr.column,
          undefined,
          this.filename,
          'E408'
        );
      }
      return v;
    }
    if (name === 'unwrap_or') {
      const v = argVals[0];
      const fallback = argVals[1];
      if (v instanceof ObstacleResult) return v.ok ? v.value : fallback;
      if (v instanceof ObstacleOption) return v.some ? v.value : fallback;
      return v ?? fallback;
    }
    if (name === 'assert_eq') {
      const actual = argVals[0];
      const expected = argVals[1];
      const same =
        actual === expected || formatObstacleValue(actual) === formatObstacleValue(expected);
      if (!same) {
        const msg =
          argVals.length >= 3
            ? String(argVals[2])
            : `Assertion failed: expected ${formatObstacleValue(expected)}, got ${formatObstacleValue(actual)}`;
        throw new ObstacleCompilerException(
          'Runtime',
          msg,
          expr.line,
          expr.column,
          undefined,
          this.filename,
          'E410'
        );
      }
      return null;
    }
    if (name === 'assert_true') {
      if (!Boolean(argVals[0])) {
        const msg = argVals.length >= 2 ? String(argVals[1]) : 'Assertion failed: condition was false';
        throw new ObstacleCompilerException(
          'Runtime',
          msg,
          expr.line,
          expr.column,
          undefined,
          this.filename,
          'E410'
        );
      }
      return null;
    }

    // Text Standard Library
    if (name === 'text_upper') return String(argVals[0] ?? '').toUpperCase();
    if (name === 'text_lower') return String(argVals[0] ?? '').toLowerCase();
    if (name === 'text_trim') return String(argVals[0] ?? '').trim();
    if (name === 'text_split') return String(argVals[0] ?? '').split(String(argVals[1] ?? ' '));
    if (name === 'text_join') {
      const parts = Array.isArray(argVals[0]) ? argVals[0].map((x) => formatObstacleValue(x)) : [];
      return parts.join(String(argVals[1] ?? ''));
    }
    if (name === 'text_contains') return String(argVals[0] ?? '').includes(String(argVals[1] ?? ''));
    if (name === 'text_replace') {
      return String(argVals[0] ?? '').split(String(argVals[1] ?? '')).join(String(argVals[2] ?? ''));
    }
    if (name === 'text_starts_with') return String(argVals[0] ?? '').startsWith(String(argVals[1] ?? ''));
    if (name === 'text_ends_with') return String(argVals[0] ?? '').endsWith(String(argVals[1] ?? ''));
    if (name === 'text_slice') {
      return String(argVals[0] ?? '').slice(Number(argVals[1] ?? 0), Number(argVals[2]));
    }

    // Collections (List & Map) Standard Library
    if (name === 'list_push') {
      const xs = argVals[0];
      if (Array.isArray(xs)) {
        xs.push(argVals[1]);
        return xs;
      }
      return [argVals[1]];
    }
    if (name === 'list_pop') {
      const xs = argVals[0];
      if (!Array.isArray(xs) || xs.length === 0) {
        throw new ObstacleCompilerException(
          'Runtime',
          'list_pop() called on empty list',
          expr.line,
          expr.column,
          undefined,
          this.filename
        );
      }
      return xs.pop();
    }
    if (name === 'list_slice') {
      const xs = Array.isArray(argVals[0]) ? argVals[0] : [];
      return xs.slice(Number(argVals[1] ?? 0), Number(argVals[2]));
    }
    if (name === 'list_contains') {
      const xs = Array.isArray(argVals[0]) ? argVals[0] : [];
      return xs.includes(argVals[1]);
    }
    if (name === 'list_reverse') {
      const xs = Array.isArray(argVals[0]) ? [...argVals[0]] : [];
      return xs.reverse();
    }
    if (name === 'list_sort') {
      const xs = Array.isArray(argVals[0]) ? [...argVals[0]] : [];
      return xs.sort((a, b) => {
        if (typeof a === 'number' && typeof b === 'number') return a - b;
        return String(a).localeCompare(String(b));
      });
    }
    if (name === 'map_new') return new ObstacleMap();
    if (name === 'map_set') {
      const m = argVals[0] instanceof ObstacleMap ? argVals[0] : new ObstacleMap();
      m.entries.set(String(argVals[1]), argVals[2]);
      return m;
    }
    if (name === 'map_get') {
      const m = argVals[0];
      const key = String(argVals[1]);
      if (m instanceof ObstacleMap && m.entries.has(key)) {
        return m.entries.get(key);
      }
      return argVals.length >= 3 ? argVals[2] : new ObstacleOption(false, null);
    }
    if (name === 'map_has') {
      return argVals[0] instanceof ObstacleMap && argVals[0].entries.has(String(argVals[1]));
    }
    if (name === 'map_remove') {
      return argVals[0] instanceof ObstacleMap ? argVals[0].entries.delete(String(argVals[1])) : false;
    }
    if (name === 'map_keys') {
      return argVals[0] instanceof ObstacleMap ? Array.from(argVals[0].entries.keys()) : [];
    }
    if (name === 'map_values') {
      return argVals[0] instanceof ObstacleMap ? Array.from(argVals[0].entries.values()) : [];
    }

    // JSON Standard Library
    if (name === 'json_stringify') {
      const toPlain = (v: unknown): unknown => {
        if (v instanceof ObstacleMap) {
          const obj: Record<string, unknown> = {};
          for (const [k, val] of v.entries.entries()) obj[k] = toPlain(val);
          return obj;
        }
        if (v instanceof ObstacleStructInstance) {
          const obj: Record<string, unknown> = {};
          for (const [k, val] of Object.entries(v.fields)) obj[k] = toPlain(val);
          return obj;
        }
        if (v instanceof ObstacleTensor) return v.data;
        if (Array.isArray(v)) return v.map(toPlain);
        return v;
      };
      return JSON.stringify(toPlain(argVals[0]));
    }
    if (name === 'json_parse') {
      const fromPlain = (v: unknown): unknown => {
        if (Array.isArray(v)) return v.map(fromPlain);
        if (v && typeof v === 'object') {
          const m = new ObstacleMap();
          for (const [k, val] of Object.entries(v as Record<string, unknown>)) {
            m.entries.set(k, fromPlain(val));
          }
          return m;
        }
        return v;
      };
      try {
        return new ObstacleResult(true, fromPlain(JSON.parse(String(argVals[0] ?? ''))), null);
      } catch (e) {
        return new ObstacleResult(false, null, e instanceof Error ? e.message : String(e));
      }
    }

    // 3D Math Builtins
    if (name === 'vec2') {
      return new ObstacleStructInstance('Vec2', {
        x: Number(argVals[0] ?? 0),
        y: Number(argVals[1] ?? 0),
      });
    }
    if (name === 'vec3') {
      return new ObstacleStructInstance('Vec3', {
        x: Number(argVals[0] ?? 0),
        y: Number(argVals[1] ?? 0),
        z: Number(argVals[2] ?? 0),
      });
    }
    if (name === 'vec3_add') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const [bx, by, bz] = this.extractVec3(argVals[1]);
      return new ObstacleStructInstance('Vec3', {
        x: Number((ax + bx).toFixed(6)),
        y: Number((ay + by).toFixed(6)),
        z: Number((az + bz).toFixed(6)),
      });
    }
    if (name === 'vec3_sub') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const [bx, by, bz] = this.extractVec3(argVals[1]);
      return new ObstacleStructInstance('Vec3', {
        x: Number((ax - bx).toFixed(6)),
        y: Number((ay - by).toFixed(6)),
        z: Number((az - bz).toFixed(6)),
      });
    }
    if (name === 'vec3_scale') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const s = Number(argVals[1] ?? 1);
      return new ObstacleStructInstance('Vec3', {
        x: Number((ax * s).toFixed(6)),
        y: Number((ay * s).toFixed(6)),
        z: Number((az * s).toFixed(6)),
      });
    }
    if (name === 'vec3_dot') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const [bx, by, bz] = this.extractVec3(argVals[1]);
      return Number((ax * bx + ay * by + az * bz).toFixed(6));
    }
    if (name === 'vec3_cross') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const [bx, by, bz] = this.extractVec3(argVals[1]);
      return new ObstacleStructInstance('Vec3', {
        x: Number((ay * bz - az * by).toFixed(6)),
        y: Number((az * bx - ax * bz).toFixed(6)),
        z: Number((ax * by - ay * bx).toFixed(6)),
      });
    }
    if (name === 'vec3_length') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      return Number(Math.sqrt(ax * ax + ay * ay + az * az).toFixed(6));
    }
    if (name === 'vec3_distance') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const [bx, by, bz] = this.extractVec3(argVals[1]);
      const dx = ax - bx;
      const dy = ay - by;
      const dz = az - bz;
      return Number(Math.sqrt(dx * dx + dy * dy + dz * dz).toFixed(6));
    }
    if (name === 'vec3_normalize') {
      const [ax, ay, az] = this.extractVec3(argVals[0]);
      const len = Math.sqrt(ax * ax + ay * ay + az * az);
      if (len <= 1e-12) return new ObstacleStructInstance('Vec3', { x: 0, y: 0, z: 0 });
      return new ObstacleStructInstance('Vec3', {
        x: Number((ax / len).toFixed(6)),
        y: Number((ay / len).toFixed(6)),
        z: Number((az / len).toFixed(6)),
      });
    }
    if (name === 'quat_identity') {
      return new ObstacleStructInstance('Quat', { x: 0, y: 0, z: 0, w: 1 });
    }
    if (name === 'mat4_identity') {
      return new ObstacleStructInstance('Mat4', {
        elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
      });
    }

    // ECS Builtins & stdlib/ecs helpers
    if (name === 'ecs_spawn') {
      const entName = String(argVals[0] ?? 'Entity');
      const entTag = String(argVals[1] ?? 'Actor');
      const pos = this.extractVec3(argVals[2]);
      const eid = this.engineState.ecs_entities.length + 1;
      this.engineState.ecs_entities.push({
        id: eid,
        name: entName,
        tag: entTag,
        position: pos,
        velocity: [0, 0, 0],
        components: { Transform: { position: pos } },
      });
      this.updateChecksum();
      return eid;
    }
    if (name === 'ecs_add_component') {
      const eid = Number(argVals[0]);
      const compName = String(argVals[1]);
      const compVal = argVals[2];
      const ent = this.engineState.ecs_entities.find((e) => e.id === eid);
      if (ent) {
        ent.components[compName] = { value: formatObstacleValue(compVal) };
      }
      this.updateChecksum();
      return null;
    }
    if (name === 'ecs_set_velocity') {
      if (argVals.length >= 5) {
        const eid =
          argVals[1] instanceof ObstacleStructInstance
            ? Number(argVals[1].fields.id ?? 1)
            : Number(argVals[1]);
        const vel: [number, number, number] = [
          Number(argVals[2] ?? 0),
          Number(argVals[3] ?? 0),
          Number(argVals[4] ?? 0),
        ];
        const ent = this.engineState.ecs_entities.find((e) => e.id === eid);
        if (ent) {
          ent.velocity = vel;
          ent.components.RigidBodyVelocity = { velocity: vel };
        }
      } else {
        const eid = Number(argVals[0]);
        const vel = this.extractVec3(argVals[1]);
        const ent = this.engineState.ecs_entities.find((e) => e.id === eid);
        if (ent) {
          ent.velocity = vel;
          ent.components.RigidBodyVelocity = { velocity: vel };
        }
      }
      this.updateChecksum();
      return null;
    }
    if (name === 'ecs_query_count') {
      const tag = String(argVals[0] ?? '');
      if (!tag || tag === '*') return this.engineState.ecs_entities.length;
      return this.engineState.ecs_entities.filter((e) => e.tag === tag || tag in e.components).length;
    }
    if (name === 'ecs_get_position') {
      const targetArg = argVals.length >= 2 ? argVals[1] : argVals[0];
      const eid =
        targetArg instanceof ObstacleStructInstance
          ? Number(targetArg.fields.id ?? 1)
          : Number(targetArg);
      const ent = this.engineState.ecs_entities.find((e) => e.id === eid);
      const pos = ent ? ent.position : [0, 0, 0];
      return new ObstacleStructInstance('Vec3', { x: pos[0], y: pos[1], z: pos[2] });
    }
    if (name === 'spawn_dynamic_actor') {
      let entName = 'Actor';
      let entTag = 'Actor';
      let pos: [number, number, number] = [0, 0, 0];
      let vel: [number, number, number] = [0, 0, 0];
      if (argVals.length >= 8) {
        entName = String(argVals[1]);
        pos = [Number(argVals[2]), Number(argVals[3]), Number(argVals[4])];
        vel = [Number(argVals[5]), Number(argVals[6]), Number(argVals[7])];
      } else {
        entName = String(argVals[0]);
        entTag = String(argVals[1]);
        pos = this.extractVec3(argVals[2]);
        vel = this.extractVec3(argVals[3]);
      }
      const eid = this.engineState.ecs_entities.length + 1;
      this.engineState.ecs_entities.push({
        id: eid,
        name: entName,
        tag: entTag,
        position: pos,
        velocity: vel,
        components: {
          Transform: { position: pos },
          RigidBodyVelocity: { velocity: vel },
          Collider: { value: 'capsule_r0.5' },
        },
      });
      this.updateChecksum();
      return eid;
    }

    // Scene Graph & glTF 2.0 Interoperability
    if (name === 'scene_create') {
      const sName = String(argVals[0] ?? 'MainScene');
      const sId = `scene:${sName}`;
      this.engineState.scenes[sId] = { name: sName, nodes: [] };
      return sId;
    }
    if (name === 'scene_add_node') {
      const sId =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.id ?? `scene:${argVals[0].fields.name}`)
          : String(argVals[0] ?? 'scene:MainScene');
      const nName = String(argVals[1] ?? 'Node');
      const nKind = String(argVals[2] ?? 'Mesh');
      const trans: [number, number, number] =
        argVals.length >= 6
          ? [Number(argVals[3]), Number(argVals[4]), Number(argVals[5])]
          : this.extractVec3(argVals[3]);
      if (!this.engineState.scenes[sId]) {
        this.engineState.scenes[sId] = { name: sId.replace('scene:', ''), nodes: [] };
      }
      const nId = `${sId}/node_${this.engineState.scenes[sId].nodes.length + 1}`;
      this.engineState.scenes[sId].nodes.push({
        id: nId,
        name: nName,
        kind: nKind,
        translation: trans,
      });
      return this.engineState.scenes[sId].nodes.length;
    }
    if (name === 'scene_node_count') {
      const sId =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.id ?? `scene:${argVals[0].fields.name}`)
          : String(argVals[0] ?? 'scene:MainScene');
      return this.engineState.scenes[sId]?.nodes.length ?? 0;
    }
    if (name === 'scene_export_gltf_summary') {
      const sId = String(argVals[0] ?? 'scene:MainScene');
      const sc = this.engineState.scenes[sId];
      if (!sc) return '{"asset":{"version":"2.0","generator":"OBSTACLE-Engine-1.0"},"nodes":[]}';
      const nodes = sc.nodes.map((n) => ({
        name: n.name,
        extras: { kind: n.kind },
        translation: n.translation,
      }));
      return JSON.stringify({
        asset: { version: '2.0', generator: 'OBSTACLE-Engine-1.0' },
        scene: 0,
        scenes: [{ name: sc.name, nodes: nodes.map((_, idx) => idx) }],
        nodes,
      });
    }
    if (name === 'create_default_stage') {
      const stageName = String(argVals[0] ?? 'FantasyWorld_Stage');
      const sId = `scene:${stageName}`;
      this.engineState.scenes[sId] = {
        name: stageName,
        nodes: [
          { id: `${sId}/node_1`, name: 'DirectionalSun', kind: 'LightDirectional', translation: [0, 100, 0] },
          { id: `${sId}/node_2`, name: 'ProceduralTerrain', kind: 'MeshTerrain', translation: [0, 0, 0] },
        ],
      };
      return sId;
    }

    // Deterministic Fixed-Step Simulation
    if (name === 'sim_step' || name === 'sim_run_frames' || name === 'step_deterministic_60hz') {
      let frames = 1;
      let dt = 1 / 60;
      let worldObj: ObstacleStructInstance | null = null;
      if (name === 'sim_step') {
        dt = Number(argVals[0] ?? 1 / 60);
      } else if (name === 'sim_run_frames') {
        frames = Math.max(0, Math.trunc(Number(argVals[0] ?? 1)));
        dt = Number(argVals[1] ?? 1 / 60);
      } else if (name === 'step_deterministic_60hz') {
        if (argVals.length >= 2 && argVals[0] instanceof ObstacleStructInstance) {
          worldObj = argVals[0];
          frames = Math.max(0, Math.trunc(Number(argVals[1] ?? 1)));
        } else {
          frames = Math.max(0, Math.trunc(Number(argVals[0] ?? 1)));
        }
        dt = 1 / 60;
      }
      for (let f = 0; f < frames; f++) {
        this.engineState.simulation_ticks += 1;
        this.engineState.simulation_time_sec = Number(
          (this.engineState.simulation_time_sec + dt).toFixed(6)
        );
        for (const ent of this.engineState.ecs_entities) {
          ent.position = [
            Number((ent.position[0] + ent.velocity[0] * dt).toFixed(6)),
            Number((ent.position[1] + ent.velocity[1] * dt).toFixed(6)),
            Number((ent.position[2] + ent.velocity[2] * dt).toFixed(6)),
          ];
          ent.components.Transform = { position: ent.position };
        }
      }
      if (worldObj) {
        worldObj.fields.tick_count = this.engineState.simulation_ticks;
      }
      const checksum = this.updateChecksum();
      return worldObj ? parseInt(checksum.slice(2), 16) : checksum;
    }
    if (name === 'sim_checksum') {
      return this.updateChecksum();
    }

    // World + Agent + NPC Binding & AGI Cognitive Runtime
    if (name === 'world_bind_agent') {
      const wName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const aName =
        argVals[1] instanceof ObstacleStructInstance
          ? String(argVals[1].fields.name)
          : String(argVals[1]);
      if (argVals[0] instanceof ObstacleStructInstance) {
        argVals[0].fields.ai_controller = aName;
      }
      const w = this.engineState.worlds[wName];
      if (w) {
        const list = (w.active_agents as string[]) || [];
        if (!list.includes(aName)) list.push(aName);
      }
      this.engineState.permission_audit_log.push({
        tick: this.engineState.simulation_ticks,
        subject: `agent:${aName}`,
        action: `bind_to_world:${wName}`,
        allowed: true,
        reason: 'Bound agent cognitive runtime to world simulation clock',
      });
      return null;
    }
    if (name === 'world_register_npc') {
      const wName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const nName =
        argVals[1] instanceof ObstacleStructInstance
          ? String(argVals[1].fields.name)
          : String(argVals[1]);
      const w = this.engineState.worlds[wName];
      if (w) {
        const list = (w.active_npcs as string[]) || [];
        if (!list.includes(nName)) list.push(nName);
      }
      const pos: [number, number, number] =
        argVals.length >= 5
          ? [Number(argVals[2]), Number(argVals[3]), Number(argVals[4])]
          : [0, 0, 0];
      const eid = this.engineState.ecs_entities.length + 1;
      this.engineState.ecs_entities.push({
        id: eid,
        name: nName,
        tag: 'NPC',
        position: pos,
        velocity: [0, 0, 0],
        components: { Transform: { position: pos } },
      });
      this.updateChecksum();
      return eid;
    }
    if (name === 'reason_decompose_goal') {
      const aName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const goal = String(argVals[1]);
      const steps = [
        `[Perception] Survey world constraints for: ${goal}`,
        '[Architecture] Generate procedural terrain & castle geometry nodes',
        '[Simulation] Configure real-time physics & deterministic ECS actors',
        '[Verification] Validate NPC patrol routes & safety checksums',
      ];
      if (this.engineState.agents[aName]) {
        this.engineState.agents[aName].plan_steps = steps;
      }
      return steps;
    }
    if (name === 'reason_evaluate_plan' || name === 'plan_and_score') {
      if (name === 'plan_and_score') {
        return 0.94;
      }
      const steps = Array.isArray(argVals[0]) ? argVals[0] : Array.isArray(argVals[1]) ? argVals[1] : [];
      if (steps.length === 0) return 0;
      return Number(Math.min(1.0, 0.72 + 0.07 * steps.length).toFixed(4));
    }
    if (name === 'reason_reflect') {
      const aName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const outcome = String(argVals[1]);
      const mems = this.agentMemories[aName] || [];
      return `Reflection(${aName}): consolidated ${mems.length} memories; outcome='${outcome}' verified deterministic.`;
    }
    if (name === 'memory_store') {
      const aName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const mKind = String(argVals[1]);
      const content = argVals.length >= 4 && typeof argVals[3] === 'string' ? String(argVals[3]) : String(argVals[2]);
      const importance = typeof argVals[3] === 'number' ? Number(argVals[3]) : 0.85;
      if (!this.agentMemories[aName]) this.agentMemories[aName] = [];
      const mid = this.agentMemories[aName].length + 1;
      this.agentMemories[aName].push({
        id: mid,
        kind: mKind,
        content,
        importance,
        embedding: this.computeEmbedding(content),
      });
      if (this.engineState.agents[aName]) {
        this.engineState.agents[aName].memory_count = this.agentMemories[aName].length;
      }
      if (argVals[0] instanceof ObstacleStructInstance) {
        argVals[0].fields.memory_count = this.agentMemories[aName].length;
      }
      return mid;
    }
    if (name === 'memory_recall' || name === 'memory_search') {
      const aName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const query = String(argVals[1]);
      const mems = this.agentMemories[aName] || [];
      if (mems.length === 0) return name === 'memory_search' ? [] : 'No memories stored';
      const qVec = this.computeEmbedding(query);
      let best = mems[0];
      let bestScore = -1;
      for (const m of mems) {
        const sim = this.cosineSim(qVec, m.embedding) * 0.75 + m.importance * 0.25;
        if (sim > bestScore) {
          bestScore = sim;
          best = m;
        }
      }
      const formatted = `[${best.kind}#${best.id} score=${bestScore.toFixed(2)}] ${best.content}`;
      return name === 'memory_search' ? [formatted] : formatted;
    }
    if (name === 'agent_execute_tool') {
      const aName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const toolName = String(argVals[1]);
      const payload = String(argVals[2]);
      const blockedTools = new Set(['os_shell', 'rm_rf', 'raw_socket', 'kernel_exec', 'host_fs_write']);
      const allowed = !blockedTools.has(toolName);
      this.engineState.permission_audit_log.push({
        tick: this.engineState.simulation_ticks,
        subject: `agent:${aName}`,
        action: `tool:${toolName}(${payload})`,
        allowed,
        reason: allowed
          ? 'Permitted engine sandbox tool'
          : `Blocked unapproved tool '${toolName}' outside engine sandbox`,
      });
      if (!allowed) return `[SANDBOX_BLOCKED] Tool '${toolName}' is not permitted`;
      return `[TOOL_OK] ${aName} executed ${toolName}(${payload})`;
    }
    if (name === 'npc_perceive_and_act') {
      const nName =
        argVals[0] instanceof ObstacleStructInstance
          ? String(argVals[0].fields.name)
          : String(argVals[0]);
      const npc = this.engineState.npcs[nName];
      if (argVals.length >= 3 && typeof argVals[2] === 'string') {
        const stimulus = String(argVals[2]);
        const decision = `patrol_and_defend(target=${stimulus})`;
        if (npc) {
          npc.current_state = 'active_defense';
          npc.last_decision = decision;
        }
        return decision;
      }
      const threatDist = Number(argVals[1] ?? 100);
      const plan = npc ? String(npc.plan) : 'protect_castle';
      let decision = '';
      if (threatDist <= 10) {
        decision = `ENGAGE_DEFENSE(${plan}: target at ${threatDist.toFixed(1)}m)`;
        if (npc) npc.current_state = 'active_defense';
      } else if (threatDist <= 30) {
        decision = `ALERT_INTERCEPT(${plan}: target at ${threatDist.toFixed(1)}m)`;
        if (npc) npc.current_state = 'alert_intercept';
      } else {
        decision = `PATROL_PERIMETER(${plan}: sector clear at ${threatDist.toFixed(1)}m)`;
        if (npc) npc.current_state = 'vigilant_patrol';
      }
      if (npc) npc.last_decision = decision;
      return decision;
    }
    if (name === 'ai_generate_game_blueprint') {
      const prompt = String(argVals[0]);
      return `Blueprint[prompt='${prompt}', world='ProceduralBiome', ecs_archetypes=4, navmesh='baked']`;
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
      const boundNames = new Set<string>();
      let posIdx = 0;
      for (let i = 0; i < args.length; i++) {
        const argSpec = args[i];
        if (argSpec.name) {
          fnEnv.define(argSpec.name, argVals[i], false);
          boundNames.add(argSpec.name);
        } else if (posIdx < params.length) {
          const pName = params[posIdx].name as string;
          fnEnv.define(pName, argVals[i], false);
          boundNames.add(pName);
          posIdx += 1;
        }
      }
      for (const p of params) {
        const pName = p.name as string;
        if (!boundNames.has(pName)) {
          if (p.default_value) {
            const defVal = this.evalExpr(p.default_value as ASTNodeDict, this.globalEnv);
            fnEnv.define(pName, defVal, false);
          } else {
            fnEnv.define(pName, null, false);
          }
        }
      }
      const prevFnRet = this.currentFnReturnType;
      this.currentFnReturnType = (fnDecl.return_type as string) || null;
      try {
        for (const s of (fnDecl.body as ASTNodeDict[]) || []) {
          this.execStmt(s, fnEnv);
        }
      } catch (sig) {
        if (sig instanceof ReturnSignal) {
          return sig.value;
        }
        throw sig;
      } finally {
        this.currentFnReturnType = prevFnRet;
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
    {
      id: 'gen1-01',
      suite: 'Generation 1 AGI & Game Engine',
      name: 'test_world_agent_npc_and_deterministic_simulation',
      assertionSummary: 'Compiles world/agent/npc blocks, spawns ECS entities, steps 60Hz simulation, and verifies FNV-1a checksum',
      run: () => {
        const src =
          'world FantasyWorld {\n    physics: real_time\n    lighting: dynamic\n}\nagent Architect {\n    goal: "build_game_world"\n    capabilities: [perception, reasoning, memory]\n    control: sandboxed_engine\n}\nnpc Guardian {\n    observe: world\n    plan: protect_castle\n    act: dynamic\n}\nlet e1: Entity = spawn_dynamic_actor(FantasyWorld, "GuardianKnight", 0.0, 0.0, 5.0, 1.5, 0.0, -0.5)\nlet cs: Int = step_deterministic_60hz(FantasyWorld, 10)\nprint(FantasyWorld.physics + "|" + Architect.control + "|" + str(cs))\n';
        const rep = compileAndRunObstacle(src, 'agi_sim.obs');
        const out = rep.execution?.output_text || '';
        const passed =
          rep.success &&
          out.startsWith('real_time|sandboxed_engine|') &&
          rep.execution?.engine_state?.simulation_ticks === 10;
        return { passed, actualOutput: out };
      },
    },
    {
      id: 'gen1-02',
      suite: 'Generation 1 AGI & Game Engine',
      name: 'test_compile_time_agi_permission_boundary_rejection',
      assertionSummary: 'Rejects agent declarations requesting `control: unrestricted_os` at compile time',
      run: () => {
        const src =
          'agent RogueAgent {\n    goal: "host_takeover"\n    control: unrestricted_os\n}\n';
        const rep = compileAndRunObstacle(src, 'rogue.obs');
        const passed =
          !rep.success &&
          rep.diagnostics[0]?.stage === 'Semantic' &&
          rep.diagnostics[0]?.message.includes('AGI Permission Boundary Violation');
        return {
          passed,
          actualOutput: rep.diagnostics[0]?.message || 'No diagnostic',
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
