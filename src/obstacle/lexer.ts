import { Diagnostic, Token, TokenType } from './types';

export const KEYWORDS: Record<string, TokenType> = {
  module: TokenType.MODULE,
  import: TokenType.IMPORT,
  fn: TokenType.FN,
  action: TokenType.ACTION,
  let: TokenType.LET,
  mut: TokenType.MUT,
  store: TokenType.STORE,
  change: TokenType.CHANGE,
  seal: TokenType.SEAL,
  type: TokenType.TYPE,
  struct: TokenType.STRUCT,
  data: TokenType.DATA,
  enum: TokenType.ENUM,
  trait: TokenType.TRAIT,
  if: TokenType.IF,
  elif: TokenType.ELIF,
  else: TokenType.ELSE,
  when: TokenType.WHEN,
  otherwise: TokenType.OTHERWISE,
  for: TokenType.FOR,
  in: TokenType.IN,
  while: TokenType.WHILE,
  loop: TokenType.LOOP,
  return: TokenType.RETURN,
  break: TokenType.BREAK,
  continue: TokenType.CONTINUE,
  match: TokenType.MATCH,
  attempt: TokenType.ATTEMPT,
  rescue: TokenType.RESCUE,
  ensure: TokenType.ENSURE,
  raise: TokenType.RAISE,
  as: TokenType.AS,
  true: TokenType.BOOL_LITERAL,
  false: TokenType.BOOL_LITERAL,
  and: TokenType.AND,
  or: TokenType.OR,
  not: TokenType.NOT,
  async: TokenType.ASYNC,
  await: TokenType.AWAIT,
  tensor: TokenType.TENSOR,
  grad: TokenType.GRAD,
};

export const TYPE_KEYWORDS = new Set<string>([
  'Int',
  'Int8',
  'Int16',
  'Int32',
  'Int64',
  'UInt8',
  'UInt16',
  'UInt32',
  'UInt64',
  'Float',
  'Float16',
  'Float32',
  'Float64',
  'Bool',
  'String',
  'Text',
  'Char',
  'Byte',
  'Unit',
  'Void',
  'List',
  'Array',
  'Map',
  'Set',
  'Tuple',
  'Option',
  'Optional',
  'Result',
  'Range',
  'Error',
  'Tensor',
  'World',
  'Agent',
  'NPC',
  'Vec2',
  'Vec3',
  'Quat',
  'Mat4',
  'Entity',
  'Scene',
  'Simulation',
]);

export class ObstacleCompilerException extends Error {
  public diagnostic: Diagnostic;

  constructor(
    stage: Diagnostic['stage'],
    message: string,
    line: number,
    column: number,
    sourceLine?: string,
    filename: string = '<input>',
    code?: string,
    suggestion?: string
  ) {
    const codePart = code ? ` (${code})` : '';
    const header = `[${stage}Error]${codePart} ${filename}:${line}:${column}: ${message}`;
    let formatted = header;
    if (sourceLine !== undefined) {
      const caretOffset = Math.max(0, column - 1);
      const pointer = ' '.repeat(caretOffset) + '^';
      formatted = `${header}\n    ${sourceLine}\n    ${pointer}`;
    }
    if (suggestion) {
      formatted += `\n    Hint: ${suggestion}`;
    }
    super(formatted);
    this.diagnostic = {
      stage,
      message,
      line,
      column,
      source_line: sourceLine,
      filename,
      formatted,
      code,
      suggestion,
    };
  }
}

export class Lexer {
  private source: string;
  private filename: string;
  private lines: string[];
  private pos = 0;
  private line = 1;
  private column = 1;
  private indentStack: number[] = [0];
  private bracketDepth = 0;
  private atLineStart = true;
  private tokens: Token[] = [];

  constructor(source: string, filename: string = '<input>') {
    this.source = source.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    this.filename = filename;
    this.lines = this.source.split('\n');
  }

  private getSourceLine(lineNum: number): string | undefined {
    if (lineNum >= 1 && lineNum <= this.lines.length) {
      return this.lines[lineNum - 1];
    }
    return undefined;
  }

  private peek(offset = 0): string {
    const idx = this.pos + offset;
    if (idx >= this.source.length) return '\0';
    return this.source[idx];
  }

  private advance(): string {
    const ch = this.peek();
    this.pos += 1;
    if (ch === '\n') {
      this.line += 1;
      this.column = 1;
    } else {
      this.column += 1;
    }
    return ch;
  }

  private emit(
    type: TokenType,
    lexeme: string,
    literal: unknown = null,
    line = this.line,
    column = this.column
  ): void {
    this.tokens.push({ type, lexeme, literal, line, column });
  }

  public tokenize(): Token[] {
    while (this.pos < this.source.length) {
      if (this.atLineStart) {
        this.handleLineStart();
        if (this.pos >= this.source.length) break;
        if (this.atLineStart) continue;
      }

      const ch = this.peek();

      if (ch === ' ' || ch === '\t') {
        if (ch === '\t') {
          throw new ObstacleCompilerException(
            'Lex',
            'Tabs are not permitted for indentation or spacing in OBSTACLE; use spaces',
            this.line,
            this.column,
            this.getSourceLine(this.line),
            this.filename
          );
        }
        this.advance();
        continue;
      }

      if (ch === '#') {
        while (this.peek() !== '\n' && this.peek() !== '\0') {
          this.advance();
        }
        continue;
      }

      if (ch === '\n') {
        const lineNum = this.line;
        const colNum = this.column;
        this.advance();
        if (this.bracketDepth === 0) {
          const last = this.tokens[this.tokens.length - 1];
          if (
            last &&
            last.type !== TokenType.NEWLINE &&
            last.type !== TokenType.INDENT &&
            last.type !== TokenType.DEDENT
          ) {
            this.emit(TokenType.NEWLINE, '\\n', null, lineNum, colNum);
          }
          this.atLineStart = true;
        }
        continue;
      }

      if (ch === '"') {
        this.scanString();
        continue;
      }

      if (this.isDigit(ch)) {
        this.scanNumber();
        continue;
      }

      if (this.isAlpha(ch) || ch === '_') {
        this.scanIdentifier();
        continue;
      }

      this.scanOperatorOrDelimiter();
    }

    const last = this.tokens[this.tokens.length - 1];
    if (
      last &&
      last.type !== TokenType.NEWLINE &&
      last.type !== TokenType.INDENT &&
      last.type !== TokenType.DEDENT
    ) {
      this.emit(TokenType.NEWLINE, '\\n', null, this.line, this.column);
    }

    while (this.indentStack.length > 1) {
      this.indentStack.pop();
      this.emit(TokenType.DEDENT, '<DEDENT>', null, this.line, 1);
    }

    this.emit(TokenType.EOF, '', null, this.line, this.column);
    return this.tokens;
  }

  private handleLineStart(): void {
    let indentCount = 0;
    const lineNum = this.line;

    while (this.peek() === ' ') {
      indentCount += 1;
      this.advance();
    }

    if (this.peek() === '\t') {
      throw new ObstacleCompilerException(
        'Lex',
        'Tab characters are not allowed in indentation; use 4 spaces per block level',
        this.line,
        this.column,
        this.getSourceLine(this.line),
        this.filename
      );
    }

    if (this.peek() === '#') {
      while (this.peek() !== '\n' && this.peek() !== '\0') {
        this.advance();
      }
    }

    if (this.peek() === '\n') {
      this.advance();
      this.atLineStart = true;
      return;
    }

    if (this.peek() === '\0') {
      this.atLineStart = false;
      return;
    }

    this.atLineStart = false;
    if (this.bracketDepth > 0) return;

    const currentIndent = this.indentStack[this.indentStack.length - 1];
    if (indentCount > currentIndent) {
      this.indentStack.push(indentCount);
      this.emit(TokenType.INDENT, '<INDENT>', indentCount, lineNum, 1);
    } else if (indentCount < currentIndent) {
      while (
        this.indentStack.length > 1 &&
        this.indentStack[this.indentStack.length - 1] > indentCount
      ) {
        this.indentStack.pop();
        this.emit(TokenType.DEDENT, '<DEDENT>', indentCount, lineNum, 1);
      }
      if (this.indentStack[this.indentStack.length - 1] !== indentCount) {
        throw new ObstacleCompilerException(
          'Lex',
          `Inconsistent indentation: column ${indentCount} does not match any outer indentation level [${this.indentStack.join(', ')}]`,
          lineNum,
          indentCount + 1,
          this.getSourceLine(lineNum),
          this.filename
        );
      }
    }
  }

  private scanString(): void {
    const startLine = this.line;
    const startCol = this.column;
    this.advance(); // opening '"'
    const chars: string[] = [];

    while (true) {
      const ch = this.peek();
      if (ch === '\0' || ch === '\n') {
        throw new ObstacleCompilerException(
          'Lex',
          'Unterminated string literal',
          startLine,
          startCol,
          this.getSourceLine(startLine),
          this.filename
        );
      }
      if (ch === '"') {
        this.advance();
        break;
      }
      if (ch === '\\') {
        this.advance();
        const esc = this.peek();
        const escapeMap: Record<string, string> = {
          n: '\n',
          t: '\t',
          r: '\r',
          '"': '"',
          '\\': '\\',
          '0': '\0',
        };
        if (!(esc in escapeMap)) {
          throw new ObstacleCompilerException(
            'Lex',
            `Invalid string escape sequence '\\${esc}'`,
            this.line,
            this.column,
            this.getSourceLine(this.line),
            this.filename
          );
        }
        chars.push(escapeMap[esc]);
        this.advance();
      } else {
        chars.push(this.advance());
      }
    }

    const value = chars.join('');
    this.emit(TokenType.STRING_LITERAL, `"${value}"`, value, startLine, startCol);
  }

  private scanNumber(): void {
    const startLine = this.line;
    const startCol = this.column;
    const startPos = this.pos;
    let isFloat = false;

    while (this.isDigit(this.peek()) || this.peek() === '_') {
      this.advance();
    }

    if (this.peek() === '.' && this.isDigit(this.peek(1))) {
      isFloat = true;
      this.advance();
      while (this.isDigit(this.peek()) || this.peek() === '_') {
        this.advance();
      }
    }

    if (this.peek() === 'e' || this.peek() === 'E') {
      isFloat = true;
      this.advance();
      if (this.peek() === '+' || this.peek() === '-') {
        this.advance();
      }
      if (!this.isDigit(this.peek())) {
        throw new ObstacleCompilerException(
          'Lex',
          'Malformed scientific notation in numeric literal',
          startLine,
          this.column,
          this.getSourceLine(startLine),
          this.filename
        );
      }
      while (this.isDigit(this.peek()) || this.peek() === '_') {
        this.advance();
      }
    }

    const raw = this.source.slice(startPos, this.pos);
    const clean = raw.replace(/_/g, '');
    if (isFloat) {
      this.emit(TokenType.FLOAT_LITERAL, raw, parseFloat(clean), startLine, startCol);
    } else {
      this.emit(TokenType.INT_LITERAL, raw, parseInt(clean, 10), startLine, startCol);
    }
  }

  private scanIdentifier(): void {
    const startLine = this.line;
    const startCol = this.column;
    const startPos = this.pos;

    while (this.isAlphaNumeric(this.peek()) || this.peek() === '_') {
      this.advance();
    }

    const lexeme = this.source.slice(startPos, this.pos);
    if (Object.prototype.hasOwnProperty.call(KEYWORDS, lexeme)) {
      const tokenType = KEYWORDS[lexeme];
      const literal = lexeme === 'true' ? true : lexeme === 'false' ? false : null;
      this.emit(tokenType, lexeme, literal, startLine, startCol);
    } else if (TYPE_KEYWORDS.has(lexeme)) {
      this.emit(TokenType.TYPE_IDENTIFIER, lexeme, lexeme, startLine, startCol);
    } else {
      this.emit(TokenType.IDENTIFIER, lexeme, lexeme, startLine, startCol);
    }
  }

  private scanOperatorOrDelimiter(): void {
    const startLine = this.line;
    const startCol = this.column;
    const ch = this.advance();
    const nxt = this.peek();

    // 3-character operator: ..=
    if (ch === '.' && nxt === '.' && this.peek(1) === '=') {
      this.advance();
      this.advance();
      this.emit(TokenType.DOT_DOT_EQ, '..=', null, startLine, startCol);
      return;
    }

    const twoChar = ch + nxt;

    const twoCharMap: Record<string, TokenType> = {
      '->': TokenType.ARROW,
      '=>': TokenType.FAT_ARROW,
      '..': TokenType.DOT_DOT,
      '==': TokenType.EQ,
      '!=': TokenType.NEQ,
      '<=': TokenType.LTE,
      '>=': TokenType.GTE,
      '+=': TokenType.PLUS_ASSIGN,
      '-=': TokenType.MINUS_ASSIGN,
      '*=': TokenType.STAR_ASSIGN,
      '/=': TokenType.SLASH_ASSIGN,
      '**': TokenType.POWER,
    };

    if (twoChar in twoCharMap) {
      this.advance();
      this.emit(twoCharMap[twoChar], twoChar, null, startLine, startCol);
      return;
    }

    const singleCharMap: Record<string, TokenType> = {
      '+': TokenType.PLUS,
      '-': TokenType.MINUS,
      '*': TokenType.STAR,
      '/': TokenType.SLASH,
      '%': TokenType.PERCENT,
      '@': TokenType.AT,
      '<': TokenType.LT,
      '>': TokenType.GT,
      '=': TokenType.ASSIGN,
      '?': TokenType.QUESTION,
      ':': TokenType.COLON,
      ',': TokenType.COMMA,
      '.': TokenType.DOT,
      '(': TokenType.LPAREN,
      ')': TokenType.RPAREN,
      '[': TokenType.LBRACKET,
      ']': TokenType.RBRACKET,
      '{': TokenType.LBRACE,
      '}': TokenType.RBRACE,
    };

    if (ch in singleCharMap) {
      if (ch === '(' || ch === '[' || ch === '{') {
        this.bracketDepth += 1;
      } else if (ch === ')' || ch === ']' || ch === '}') {
        this.bracketDepth = Math.max(0, this.bracketDepth - 1);
      }
      this.emit(singleCharMap[ch], ch, null, startLine, startCol);
      return;
    }

    throw new ObstacleCompilerException(
      'Lex',
      `Unexpected character '${ch}'`,
      startLine,
      startCol,
      this.getSourceLine(startLine),
      this.filename
    );
  }

  private isDigit(ch: string): boolean {
    return ch >= '0' && ch <= '9';
  }

  private isAlpha(ch: string): boolean {
    return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z');
  }

  private isAlphaNumeric(ch: string): boolean {
    return this.isAlpha(ch) || this.isDigit(ch);
  }
}
