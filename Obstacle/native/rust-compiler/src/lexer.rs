use crate::diagnostics::{json_escape, CompilerDiagnostic, DiagnosticPhase};

#[allow(non_camel_case_types)]
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TokenType {
    // Structural & Whitespace
    NEWLINE,
    INDENT,
    DEDENT,
    EOF,

    // Identifiers & Literals
    IDENT,
    INT_LIT,
    FLOAT_LIT,
    STRING_LIT,
    BOOL_LIT,

    // Keywords
    MODULE,
    IMPORT,
    FN,
    LET,
    MUT,
    IF,
    ELIF,
    ELSE,
    FOR,
    IN,
    WHILE,
    RETURN,
    TYPE,
    STRUCT,
    MODEL,
    WORLD,
    AGENT,
    NPC,
    AND,
    OR,
    NOT,

    // Operators
    PLUS,
    MINUS,
    STAR,
    SLASH,
    PERCENT,
    POWER,
    MATMUL,
    EQ,
    NEQ,
    LT,
    LTE,
    GT,
    GTE,
    ASSIGN,
    PLUS_ASSIGN,
    MINUS_ASSIGN,
    STAR_ASSIGN,
    SLASH_ASSIGN,
    ARROW,

    // Delimiters
    LPAREN,
    RPAREN,
    LBRACKET,
    RBRACKET,
    LBRACE,
    RBRACE,
    COLON,
    COMMA,
    DOT,
}

impl TokenType {
    pub fn as_str(&self) -> &'static str {
        match self {
            TokenType::NEWLINE => "NEWLINE",
            TokenType::INDENT => "INDENT",
            TokenType::DEDENT => "DEDENT",
            TokenType::EOF => "EOF",
            TokenType::IDENT => "IDENT",
            TokenType::INT_LIT => "INT_LIT",
            TokenType::FLOAT_LIT => "FLOAT_LIT",
            TokenType::STRING_LIT => "STRING_LIT",
            TokenType::BOOL_LIT => "BOOL_LIT",
            TokenType::MODULE => "MODULE",
            TokenType::IMPORT => "IMPORT",
            TokenType::FN => "FN",
            TokenType::LET => "LET",
            TokenType::MUT => "MUT",
            TokenType::IF => "IF",
            TokenType::ELIF => "ELIF",
            TokenType::ELSE => "ELSE",
            TokenType::FOR => "FOR",
            TokenType::IN => "IN",
            TokenType::WHILE => "WHILE",
            TokenType::RETURN => "RETURN",
            TokenType::TYPE => "TYPE",
            TokenType::STRUCT => "STRUCT",
            TokenType::MODEL => "MODEL",
            TokenType::WORLD => "WORLD",
            TokenType::AGENT => "AGENT",
            TokenType::NPC => "NPC",
            TokenType::AND => "AND",
            TokenType::OR => "OR",
            TokenType::NOT => "NOT",
            TokenType::PLUS => "PLUS",
            TokenType::MINUS => "MINUS",
            TokenType::STAR => "STAR",
            TokenType::SLASH => "SLASH",
            TokenType::PERCENT => "PERCENT",
            TokenType::POWER => "POWER",
            TokenType::MATMUL => "MATMUL",
            TokenType::EQ => "EQ",
            TokenType::NEQ => "NEQ",
            TokenType::LT => "LT",
            TokenType::LTE => "LTE",
            TokenType::GT => "GT",
            TokenType::GTE => "GTE",
            TokenType::ASSIGN => "ASSIGN",
            TokenType::PLUS_ASSIGN => "PLUS_ASSIGN",
            TokenType::MINUS_ASSIGN => "MINUS_ASSIGN",
            TokenType::STAR_ASSIGN => "STAR_ASSIGN",
            TokenType::SLASH_ASSIGN => "SLASH_ASSIGN",
            TokenType::ARROW => "ARROW",
            TokenType::LPAREN => "LPAREN",
            TokenType::RPAREN => "RPAREN",
            TokenType::LBRACKET => "LBRACKET",
            TokenType::RBRACKET => "RBRACKET",
            TokenType::LBRACE => "LBRACE",
            TokenType::RBRACE => "RBRACE",
            TokenType::COLON => "COLON",
            TokenType::COMMA => "COMMA",
            TokenType::DOT => "DOT",
        }
    }
}

#[derive(Debug, Clone)]
pub struct Token {
    pub kind: TokenType,
    pub value: String,
    pub line: usize,
    pub column: usize,
}

impl Token {
    pub fn to_json(&self) -> String {
        format!(
            "{{\"type\":\"{}\",\"value\":\"{}\",\"line\":{},\"column\":{}}}",
            self.kind.as_str(),
            json_escape(&self.value),
            self.line,
            self.column
        )
    }
}

pub struct Lexer {
    source_lines: Vec<String>,
    filename: String,
}

impl Lexer {
    pub fn new(source: &str, filename: impl Into<String>) -> Self {
        let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
        let source_lines = normalized.split('\n').map(|s| s.to_string()).collect();
        Self {
            source_lines,
            filename: filename.into(),
        }
    }

    pub fn tokenize(&self) -> Result<Vec<Token>, CompilerDiagnostic> {
        let mut tokens: Vec<Token> = Vec::new();
        let mut indent_stack: Vec<usize> = vec![0];
        let mut bracket_depth: usize = 0;

        for (line_idx, raw_line) in self.source_lines.iter().enumerate() {
            let line_num = line_idx + 1;
            let chars: Vec<char> = raw_line.chars().collect();
            let n = chars.len();
            let mut col_idx = 0;

            // Count leading indentation outside brackets/braces
            if bracket_depth == 0 {
                let mut indent_spaces = 0;
                while col_idx < n {
                    if chars[col_idx] == ' ' {
                        indent_spaces += 1;
                        col_idx += 1;
                    } else if chars[col_idx] == '\t' {
                        return Err(CompilerDiagnostic::new(
                            DiagnosticPhase::Lex,
                            "Tab characters are not permitted for indentation; use 4 spaces",
                            &self.filename,
                            line_num,
                            col_idx + 1,
                            Some(raw_line.clone()),
                        ));
                    } else {
                        break;
                    }
                }

                // Skip blank or comment-only lines
                if col_idx >= n || chars[col_idx] == '#' {
                    continue;
                }

                let current_indent = *indent_stack.last().unwrap();
                if indent_spaces > current_indent {
                    if (indent_spaces - current_indent) % 4 != 0 {
                        return Err(CompilerDiagnostic::new(
                            DiagnosticPhase::Lex,
                            format!(
                                "Invalid indentation level ({} spaces); OBSTACLE requires 4 spaces per block level",
                                indent_spaces
                            ),
                            &self.filename,
                            line_num,
                            1,
                            Some(raw_line.clone()),
                        ));
                    }
                    indent_stack.push(indent_spaces);
                    tokens.push(Token {
                        kind: TokenType::INDENT,
                        value: format!("<INDENT:{}>", indent_spaces),
                        line: line_num,
                        column: 1,
                    });
                } else if indent_spaces < current_indent {
                    while *indent_stack.last().unwrap() > indent_spaces {
                        indent_stack.pop();
                        tokens.push(Token {
                            kind: TokenType::DEDENT,
                            value: format!("<DEDENT:{}>", *indent_stack.last().unwrap()),
                            line: line_num,
                            column: 1,
                        });
                    }
                    if *indent_stack.last().unwrap() != indent_spaces {
                        return Err(CompilerDiagnostic::new(
                            DiagnosticPhase::Lex,
                            format!(
                                "Unindent ({} spaces) does not match any outer indentation level",
                                indent_spaces
                            ),
                            &self.filename,
                            line_num,
                            1,
                            Some(raw_line.clone()),
                        ));
                    }
                }
            }

            let mut emitted_on_line = false;
            while col_idx < n {
                let ch = chars[col_idx];
                let col_num = col_idx + 1;

                if ch == ' ' || ch == '\t' {
                    col_idx += 1;
                    continue;
                }
                if ch == '#' {
                    break;
                }

                // String literal
                if ch == '"' {
                    col_idx += 1;
                    let mut s = String::new();
                    let mut closed = false;
                    while col_idx < n {
                        let c = chars[col_idx];
                        if c == '"' {
                            col_idx += 1;
                            closed = true;
                            break;
                        }
                        if c == '\\' {
                            col_idx += 1;
                            if col_idx >= n {
                                break;
                            }
                            let esc = chars[col_idx];
                            match esc {
                                'n' => s.push('\n'),
                                't' => s.push('\t'),
                                'r' => s.push('\r'),
                                '"' => s.push('"'),
                                '\\' => s.push('\\'),
                                other => s.push(other),
                            }
                            col_idx += 1;
                        } else {
                            s.push(c);
                            col_idx += 1;
                        }
                    }
                    if !closed {
                        return Err(CompilerDiagnostic::new(
                            DiagnosticPhase::Lex,
                            "Unterminated string literal",
                            &self.filename,
                            line_num,
                            col_num,
                            Some(raw_line.clone()),
                        ));
                    }
                    tokens.push(Token {
                        kind: TokenType::STRING_LIT,
                        value: s,
                        line: line_num,
                        column: col_num,
                    });
                    emitted_on_line = true;
                    continue;
                }

                // Numeric literal
                if ch.is_ascii_digit() {
                    let start = col_idx;
                    let mut is_float = false;
                    while col_idx < n && chars[col_idx].is_ascii_digit() {
                        col_idx += 1;
                    }
                    if col_idx < n && chars[col_idx] == '.' && (col_idx + 1 < n && chars[col_idx + 1].is_ascii_digit()) {
                        is_float = true;
                        col_idx += 1;
                        while col_idx < n && chars[col_idx].is_ascii_digit() {
                            col_idx += 1;
                        }
                    }
                    let num_str: String = chars[start..col_idx].iter().collect();
                    tokens.push(Token {
                        kind: if is_float { TokenType::FLOAT_LIT } else { TokenType::INT_LIT },
                        value: num_str,
                        line: line_num,
                        column: col_num,
                    });
                    emitted_on_line = true;
                    continue;
                }

                // Identifier or Keyword
                if ch.is_ascii_alphabetic() || ch == '_' {
                    let start = col_idx;
                    while col_idx < n && (chars[col_idx].is_ascii_alphanumeric() || chars[col_idx] == '_') {
                        col_idx += 1;
                    }
                    let word: String = chars[start..col_idx].iter().collect();
                    let kind = match word.as_str() {
                        "module" => TokenType::MODULE,
                        "import" => TokenType::IMPORT,
                        "fn" => TokenType::FN,
                        "let" => TokenType::LET,
                        "mut" => TokenType::MUT,
                        "if" => TokenType::IF,
                        "elif" => TokenType::ELIF,
                        "else" => TokenType::ELSE,
                        "for" => TokenType::FOR,
                        "in" => TokenType::IN,
                        "while" => TokenType::WHILE,
                        "return" => TokenType::RETURN,
                        "type" => TokenType::TYPE,
                        "struct" => TokenType::STRUCT,
                        "model" => TokenType::MODEL,
                        "world" => TokenType::WORLD,
                        "agent" => TokenType::AGENT,
                        "npc" => TokenType::NPC,
                        "true" | "false" => TokenType::BOOL_LIT,
                        "and" => TokenType::AND,
                        "or" => TokenType::OR,
                        "not" => TokenType::NOT,
                        _ => TokenType::IDENT,
                    };
                    tokens.push(Token {
                        kind,
                        value: word,
                        line: line_num,
                        column: col_num,
                    });
                    emitted_on_line = true;
                    continue;
                }

                // Two-character operators
                if col_idx + 1 < n {
                    let pair: String = chars[col_idx..=col_idx + 1].iter().collect();
                    let matched_pair = match pair.as_str() {
                        "**" => Some(TokenType::POWER),
                        "->" => Some(TokenType::ARROW),
                        "==" => Some(TokenType::EQ),
                        "!=" => Some(TokenType::NEQ),
                        "<=" => Some(TokenType::LTE),
                        ">=" => Some(TokenType::GTE),
                        "+=" => Some(TokenType::PLUS_ASSIGN),
                        "-=" => Some(TokenType::MINUS_ASSIGN),
                        "*=" => Some(TokenType::STAR_ASSIGN),
                        "/=" => Some(TokenType::SLASH_ASSIGN),
                        _ => None,
                    };
                    if let Some(tk) = matched_pair {
                        tokens.push(Token {
                            kind: tk,
                            value: pair,
                            line: line_num,
                            column: col_num,
                        });
                        col_idx += 2;
                        emitted_on_line = true;
                        continue;
                    }
                }

                // Single-character operators and delimiters
                let single_kind = match ch {
                    '+' => Some(TokenType::PLUS),
                    '-' => Some(TokenType::MINUS),
                    '*' => Some(TokenType::STAR),
                    '/' => Some(TokenType::SLASH),
                    '%' => Some(TokenType::PERCENT),
                    '@' => Some(TokenType::MATMUL),
                    '<' => Some(TokenType::LT),
                    '>' => Some(TokenType::GT),
                    '=' => Some(TokenType::ASSIGN),
                    '(' => {
                        bracket_depth += 1;
                        Some(TokenType::LPAREN)
                    }
                    ')' => {
                        bracket_depth = bracket_depth.saturating_sub(1);
                        Some(TokenType::RPAREN)
                    }
                    '[' => {
                        bracket_depth += 1;
                        Some(TokenType::LBRACKET)
                    }
                    ']' => {
                        bracket_depth = bracket_depth.saturating_sub(1);
                        Some(TokenType::RBRACKET)
                    }
                    '{' => {
                        bracket_depth += 1;
                        Some(TokenType::LBRACE)
                    }
                    '}' => {
                        bracket_depth = bracket_depth.saturating_sub(1);
                        Some(TokenType::RBRACE)
                    }
                    ':' => Some(TokenType::COLON),
                    ',' => Some(TokenType::COMMA),
                    '.' => Some(TokenType::DOT),
                    _ => None,
                };

                if let Some(tk) = single_kind {
                    tokens.push(Token {
                        kind: tk,
                        value: ch.to_string(),
                        line: line_num,
                        column: col_num,
                    });
                    col_idx += 1;
                    emitted_on_line = true;
                } else {
                    return Err(CompilerDiagnostic::new(
                        DiagnosticPhase::Lex,
                        format!("Unexpected character '{}'", ch),
                        &self.filename,
                        line_num,
                        col_num,
                        Some(raw_line.clone()),
                    ));
                }
            }

            if emitted_on_line && bracket_depth == 0 {
                tokens.push(Token {
                    kind: TokenType::NEWLINE,
                    value: "\\n".to_string(),
                    line: line_num,
                    column: n + 1,
                });
            }
        }

        let eof_line = self.source_lines.len().max(1);
        while indent_stack.len() > 1 {
            indent_stack.pop();
            tokens.push(Token {
                kind: TokenType::DEDENT,
                value: format!("<DEDENT:{}>", *indent_stack.last().unwrap()),
                line: eof_line,
                column: 1,
            });
        }

        tokens.push(Token {
            kind: TokenType::EOF,
            value: "".to_string(),
            line: eof_line,
            column: 1,
        });

        Ok(tokens)
    }
}
