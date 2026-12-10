use crate::diagnostics::{json_escape, CompilerDiagnostic, DiagnosticPhase};

/// Complete catalog of official OBSTACLE v1.0 reserved keywords.
pub const RESERVED_KEYWORDS_V1: &[&str] = &[
    // Declarations
    "store",
    "change",
    "seal",
    // Functions
    "action",
    "return",
    "async",
    "await",
    // Modules
    "module",
    "import",
    "export",
    "private",
    // Types
    "type",
    "data",
    "interface",
    "implement",
    "generic",
    "as",
    // Control flow
    "when",
    "otherwise",
    "match",
    "loop",
    "while",
    "for",
    "in",
    "break",
    "continue",
    // Errors
    "attempt",
    "rescue",
    "raise",
    "ensure",
    "recover",
    // Memory & Ownership
    "own",
    "borrow",
    "share",
    "release",
    // Concurrency
    "parallel",
    "spawn",
    "join",
    "atomic",
    // Compilation
    "compile",
    "inline",
    "native",
    "unsafe",
    // AI & AGI
    "agent",
    "network",
    "model",
    "memory",
    "goal",
    "tool",
    "reason",
    "train",
    "infer",
    "allow",
    // Game development
    "world",
    "scene",
    "entity",
    "component",
    "system",
    "on",
    "physics",
    "render",
    // Boolean & Logical
    "true",
    "false",
    "and",
    "or",
    "not",
];

pub fn is_reserved_keyword(word: &str) -> bool {
    RESERVED_KEYWORDS_V1.contains(&word)
}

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
    CHAR_LIT,
    BOOL_LIT,

    // Official v1.0 Declaration Keywords (+ legacy v0.1 aliases)
    STORE,
    CHANGE,
    SEAL,
    LET,
    MUT,

    // Official v1.0 Function Keywords (+ legacy v0.1 aliases)
    ACTION,
    FN,
    RETURN,
    ASYNC,
    AWAIT,

    // Official v1.0 Module Keywords
    MODULE,
    IMPORT,
    EXPORT,
    PRIVATE,

    // Official v1.0 Type Keywords
    TYPE,
    DATA,
    STRUCT,
    INTERFACE,
    IMPLEMENT,
    GENERIC,
    AS,

    // Official v1.0 Control Flow Keywords (+ legacy v0.1 aliases)
    WHEN,
    OTHERWISE,
    MATCH,
    LOOP,
    WHILE,
    FOR,
    IN,
    BREAK,
    CONTINUE,
    IF,
    ELIF,
    ELSE,

    // Official v1.0 Error Handling Keywords
    ATTEMPT,
    RESCUE,
    RAISE,
    ENSURE,
    RECOVER,

    // Official v1.0 Memory & Ownership Keywords
    OWN,
    BORROW,
    SHARE,
    RELEASE,

    // Official v1.0 Concurrency Keywords
    PARALLEL,
    SPAWN,
    JOIN,
    ATOMIC,

    // Official v1.0 Compilation Keywords
    COMPILE,
    INLINE,
    NATIVE,
    UNSAFE,

    // Official v1.0 AI & AGI Keywords
    AGENT,
    NETWORK,
    MODEL,
    MEMORY,
    GOAL,
    TOOL,
    REASON,
    TRAIN,
    INFER,
    ALLOW,

    // Official v1.0 Game Development Keywords
    WORLD,
    SCENE,
    ENTITY,
    COMPONENT,
    SYSTEM,
    ON,
    PHYSICS,
    RENDER,
    NPC,

    // Boolean Logical Keywords
    AND,
    OR,
    NOT,

    // Arithmetic Operators
    PLUS,
    MINUS,
    STAR,
    SLASH,
    PERCENT,
    POWER,
    MATMUL,

    // Comparison Operators
    EQ,
    NEQ,
    LT,
    LTE,
    GT,
    GTE,

    // Bitwise Operators
    BIT_AND,
    BIT_OR,
    BIT_XOR,
    BIT_NOT,
    SHL,
    SHR,

    // Assignment Operators
    ASSIGN,
    PLUS_ASSIGN,
    MINUS_ASSIGN,
    STAR_ASSIGN,
    SLASH_ASSIGN,

    // Range Operators
    RANGE,
    RANGE_INCL,

    // Optional & Error Propagation Operators
    COALESCE,
    OPT_CHAIN,
    QUESTION,

    // Arrows & Pipeline
    ARROW,
    FAT_ARROW,
    PIPE_GT,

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
            TokenType::CHAR_LIT => "CHAR_LIT",
            TokenType::BOOL_LIT => "BOOL_LIT",
            TokenType::STORE => "STORE",
            TokenType::CHANGE => "CHANGE",
            TokenType::SEAL => "SEAL",
            TokenType::LET => "LET",
            TokenType::MUT => "MUT",
            TokenType::ACTION => "ACTION",
            TokenType::FN => "FN",
            TokenType::RETURN => "RETURN",
            TokenType::ASYNC => "ASYNC",
            TokenType::AWAIT => "AWAIT",
            TokenType::MODULE => "MODULE",
            TokenType::IMPORT => "IMPORT",
            TokenType::EXPORT => "EXPORT",
            TokenType::PRIVATE => "PRIVATE",
            TokenType::TYPE => "TYPE",
            TokenType::DATA => "DATA",
            TokenType::STRUCT => "STRUCT",
            TokenType::INTERFACE => "INTERFACE",
            TokenType::IMPLEMENT => "IMPLEMENT",
            TokenType::GENERIC => "GENERIC",
            TokenType::AS => "AS",
            TokenType::WHEN => "WHEN",
            TokenType::OTHERWISE => "OTHERWISE",
            TokenType::MATCH => "MATCH",
            TokenType::LOOP => "LOOP",
            TokenType::WHILE => "WHILE",
            TokenType::FOR => "FOR",
            TokenType::IN => "IN",
            TokenType::BREAK => "BREAK",
            TokenType::CONTINUE => "CONTINUE",
            TokenType::IF => "IF",
            TokenType::ELIF => "ELIF",
            TokenType::ELSE => "ELSE",
            TokenType::ATTEMPT => "ATTEMPT",
            TokenType::RESCUE => "RESCUE",
            TokenType::RAISE => "RAISE",
            TokenType::ENSURE => "ENSURE",
            TokenType::RECOVER => "RECOVER",
            TokenType::OWN => "OWN",
            TokenType::BORROW => "BORROW",
            TokenType::SHARE => "SHARE",
            TokenType::RELEASE => "RELEASE",
            TokenType::PARALLEL => "PARALLEL",
            TokenType::SPAWN => "SPAWN",
            TokenType::JOIN => "JOIN",
            TokenType::ATOMIC => "ATOMIC",
            TokenType::COMPILE => "COMPILE",
            TokenType::INLINE => "INLINE",
            TokenType::NATIVE => "NATIVE",
            TokenType::UNSAFE => "UNSAFE",
            TokenType::AGENT => "AGENT",
            TokenType::NETWORK => "NETWORK",
            TokenType::MODEL => "MODEL",
            TokenType::MEMORY => "MEMORY",
            TokenType::GOAL => "GOAL",
            TokenType::TOOL => "TOOL",
            TokenType::REASON => "REASON",
            TokenType::TRAIN => "TRAIN",
            TokenType::INFER => "INFER",
            TokenType::ALLOW => "ALLOW",
            TokenType::WORLD => "WORLD",
            TokenType::SCENE => "SCENE",
            TokenType::ENTITY => "ENTITY",
            TokenType::COMPONENT => "COMPONENT",
            TokenType::SYSTEM => "SYSTEM",
            TokenType::ON => "ON",
            TokenType::PHYSICS => "PHYSICS",
            TokenType::RENDER => "RENDER",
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
            TokenType::BIT_AND => "BIT_AND",
            TokenType::BIT_OR => "BIT_OR",
            TokenType::BIT_XOR => "BIT_XOR",
            TokenType::BIT_NOT => "BIT_NOT",
            TokenType::SHL => "SHL",
            TokenType::SHR => "SHR",
            TokenType::ASSIGN => "ASSIGN",
            TokenType::PLUS_ASSIGN => "PLUS_ASSIGN",
            TokenType::MINUS_ASSIGN => "MINUS_ASSIGN",
            TokenType::STAR_ASSIGN => "STAR_ASSIGN",
            TokenType::SLASH_ASSIGN => "SLASH_ASSIGN",
            TokenType::RANGE => "RANGE",
            TokenType::RANGE_INCL => "RANGE_INCL",
            TokenType::COALESCE => "COALESCE",
            TokenType::OPT_CHAIN => "OPT_CHAIN",
            TokenType::QUESTION => "QUESTION",
            TokenType::ARROW => "ARROW",
            TokenType::FAT_ARROW => "FAT_ARROW",
            TokenType::PIPE_GT => "PIPE_GT",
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

    /// Returns true if this token is a contextual keyword that may also appear as a field/property/method name.
    pub fn is_contextual_name(&self) -> bool {
        matches!(
            self,
            TokenType::IDENT
                | TokenType::WORLD
                | TokenType::AGENT
                | TokenType::NETWORK
                | TokenType::MODEL
                | TokenType::MEMORY
                | TokenType::GOAL
                | TokenType::TOOL
                | TokenType::REASON
                | TokenType::TRAIN
                | TokenType::INFER
                | TokenType::ALLOW
                | TokenType::SCENE
                | TokenType::ENTITY
                | TokenType::COMPONENT
                | TokenType::SYSTEM
                | TokenType::ON
                | TokenType::PHYSICS
                | TokenType::RENDER
                | TokenType::NPC
                | TokenType::DATA
                | TokenType::TYPE
                | TokenType::COMPILE
                | TokenType::NATIVE
                | TokenType::INLINE
                | TokenType::PARALLEL
                | TokenType::SPAWN
                | TokenType::JOIN
                | TokenType::ATOMIC
        )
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

    #[allow(clippy::comparison_chain)]
    pub fn tokenize(&self) -> Result<Vec<Token>, CompilerDiagnostic> {
        let mut tokens: Vec<Token> = Vec::new();
        let mut indent_stack: Vec<usize> = vec![0];
        let mut bracket_depth: usize = 0;

        for (line_idx, raw_line) in self.source_lines.iter().enumerate() {
            let line_num = line_idx + 1;
            let chars: Vec<char> = raw_line.chars().collect();
            let n = chars.len();
            let mut col_idx = 0;

            // Count leading indentation outside parentheses/brackets/braces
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
                                '0' => s.push('\0'),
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

                // Character literal
                if ch == '\'' {
                    col_idx += 1;
                    if col_idx >= n {
                        return Err(CompilerDiagnostic::new(
                            DiagnosticPhase::Lex,
                            "Unterminated character literal",
                            &self.filename,
                            line_num,
                            col_num,
                            Some(raw_line.clone()),
                        ));
                    }
                    let c_val = if chars[col_idx] == '\\' {
                        col_idx += 1;
                        if col_idx >= n {
                            return Err(CompilerDiagnostic::new(
                                DiagnosticPhase::Lex,
                                "Unterminated escape in character literal",
                                &self.filename,
                                line_num,
                                col_num,
                                Some(raw_line.clone()),
                            ));
                        }
                        let esc = match chars[col_idx] {
                            'n' => '\n',
                            't' => '\t',
                            'r' => '\r',
                            '\'' => '\'',
                            '\\' => '\\',
                            '0' => '\0',
                            other => other,
                        };
                        col_idx += 1;
                        esc
                    } else {
                        let c = chars[col_idx];
                        col_idx += 1;
                        c
                    };
                    if col_idx >= n || chars[col_idx] != '\'' {
                        return Err(CompilerDiagnostic::new(
                            DiagnosticPhase::Lex,
                            "Character literal must contain a single character closed by '''",
                            &self.filename,
                            line_num,
                            col_num,
                            Some(raw_line.clone()),
                        ));
                    }
                    col_idx += 1;
                    tokens.push(Token {
                        kind: TokenType::CHAR_LIT,
                        value: c_val.to_string(),
                        line: line_num,
                        column: col_num,
                    });
                    emitted_on_line = true;
                    continue;
                }

                // Numeric literal (supports _ digit separators and float decimals without consuming '..' range operator)
                if ch.is_ascii_digit() {
                    let mut num_buf = String::new();
                    let mut is_float = false;
                    while col_idx < n && (chars[col_idx].is_ascii_digit() || chars[col_idx] == '_')
                    {
                        if chars[col_idx] != '_' {
                            num_buf.push(chars[col_idx]);
                        }
                        col_idx += 1;
                    }
                    if col_idx < n
                        && chars[col_idx] == '.'
                        && (col_idx + 1 < n && chars[col_idx + 1].is_ascii_digit())
                    {
                        is_float = true;
                        num_buf.push('.');
                        col_idx += 1;
                        while col_idx < n
                            && (chars[col_idx].is_ascii_digit() || chars[col_idx] == '_')
                        {
                            if chars[col_idx] != '_' {
                                num_buf.push(chars[col_idx]);
                            }
                            col_idx += 1;
                        }
                    }
                    tokens.push(Token {
                        kind: if is_float {
                            TokenType::FLOAT_LIT
                        } else {
                            TokenType::INT_LIT
                        },
                        value: num_buf,
                        line: line_num,
                        column: col_num,
                    });
                    emitted_on_line = true;
                    continue;
                }

                // Identifier or Keyword
                if ch.is_ascii_alphabetic() || ch == '_' {
                    let start = col_idx;
                    while col_idx < n
                        && (chars[col_idx].is_ascii_alphanumeric() || chars[col_idx] == '_')
                    {
                        col_idx += 1;
                    }
                    let word: String = chars[start..col_idx].iter().collect();
                    let kind = match word.as_str() {
                        // Declarations
                        "store" => TokenType::STORE,
                        "change" => TokenType::CHANGE,
                        "seal" => TokenType::SEAL,
                        "let" => TokenType::LET,
                        "mut" => TokenType::MUT,
                        // Functions
                        "action" => TokenType::ACTION,
                        "fn" => TokenType::FN,
                        "return" => TokenType::RETURN,
                        "async" => TokenType::ASYNC,
                        "await" => TokenType::AWAIT,
                        // Modules
                        "module" => TokenType::MODULE,
                        "import" => TokenType::IMPORT,
                        "export" => TokenType::EXPORT,
                        "private" => TokenType::PRIVATE,
                        // Types
                        "type" => TokenType::TYPE,
                        "data" => TokenType::DATA,
                        "struct" => TokenType::STRUCT,
                        "interface" => TokenType::INTERFACE,
                        "implement" => TokenType::IMPLEMENT,
                        "generic" => TokenType::GENERIC,
                        "as" => TokenType::AS,
                        // Control flow
                        "when" => TokenType::WHEN,
                        "otherwise" => TokenType::OTHERWISE,
                        "match" => TokenType::MATCH,
                        "loop" => TokenType::LOOP,
                        "while" => TokenType::WHILE,
                        "for" => TokenType::FOR,
                        "in" => TokenType::IN,
                        "break" => TokenType::BREAK,
                        "continue" => TokenType::CONTINUE,
                        "if" => TokenType::IF,
                        "elif" => TokenType::ELIF,
                        "else" => TokenType::ELSE,
                        // Errors
                        "attempt" => TokenType::ATTEMPT,
                        "rescue" => TokenType::RESCUE,
                        "raise" => TokenType::RAISE,
                        "ensure" => TokenType::ENSURE,
                        "recover" => TokenType::RECOVER,
                        // Memory & Ownership
                        "own" => TokenType::OWN,
                        "borrow" => TokenType::BORROW,
                        "share" => TokenType::SHARE,
                        "release" => TokenType::RELEASE,
                        // Concurrency
                        "parallel" => TokenType::PARALLEL,
                        "spawn" => TokenType::SPAWN,
                        "join" => TokenType::JOIN,
                        "atomic" => TokenType::ATOMIC,
                        // Compilation
                        "compile" => TokenType::COMPILE,
                        "inline" => TokenType::INLINE,
                        "native" => TokenType::NATIVE,
                        "unsafe" => TokenType::UNSAFE,
                        // AI & AGI
                        "agent" => TokenType::AGENT,
                        "network" => TokenType::NETWORK,
                        "model" => TokenType::MODEL,
                        "memory" => TokenType::MEMORY,
                        "goal" => TokenType::GOAL,
                        "tool" => TokenType::TOOL,
                        "reason" => TokenType::REASON,
                        "train" => TokenType::TRAIN,
                        "infer" => TokenType::INFER,
                        "allow" => TokenType::ALLOW,
                        // Game development
                        "world" => TokenType::WORLD,
                        "scene" => TokenType::SCENE,
                        "entity" => TokenType::ENTITY,
                        "component" => TokenType::COMPONENT,
                        "system" => TokenType::SYSTEM,
                        "on" => TokenType::ON,
                        "physics" => TokenType::PHYSICS,
                        "render" => TokenType::RENDER,
                        "npc" => TokenType::NPC,
                        // Booleans & Logical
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

                // Three-character operators ('..=')
                if col_idx + 2 < n
                    && chars[col_idx] == '.'
                    && chars[col_idx + 1] == '.'
                    && chars[col_idx + 2] == '='
                {
                    tokens.push(Token {
                        kind: TokenType::RANGE_INCL,
                        value: "..=".to_string(),
                        line: line_num,
                        column: col_num,
                    });
                    col_idx += 3;
                    emitted_on_line = true;
                    continue;
                }

                // Two-character operators
                if col_idx + 1 < n {
                    let pair: String = chars[col_idx..=col_idx + 1].iter().collect();
                    let matched_pair = match pair.as_str() {
                        "**" => Some(TokenType::POWER),
                        "->" => Some(TokenType::ARROW),
                        "=>" => Some(TokenType::FAT_ARROW),
                        "|>" => Some(TokenType::PIPE_GT),
                        ".." => Some(TokenType::RANGE),
                        "??" => Some(TokenType::COALESCE),
                        "?." => Some(TokenType::OPT_CHAIN),
                        "<<" => Some(TokenType::SHL),
                        ">>" => Some(TokenType::SHR),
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
                    '&' => Some(TokenType::BIT_AND),
                    '|' => Some(TokenType::BIT_OR),
                    '^' => Some(TokenType::BIT_XOR),
                    '~' => Some(TokenType::BIT_NOT),
                    '?' => Some(TokenType::QUESTION),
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
