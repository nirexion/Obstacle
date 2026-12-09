use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DiagnosticPhase {
    Lex,
    Parse,
    Semantic,
    OBIR,
    Runtime,
}

impl DiagnosticPhase {
    pub fn tag(&self) -> &'static str {
        match self {
            DiagnosticPhase::Lex => "LexError",
            DiagnosticPhase::Parse => "ParseError",
            DiagnosticPhase::Semantic => "SemanticError",
            DiagnosticPhase::OBIR => "OBIRError",
            DiagnosticPhase::Runtime => "RuntimeError",
        }
    }

    pub fn stage_name(&self) -> &'static str {
        match self {
            DiagnosticPhase::Lex => "Lex",
            DiagnosticPhase::Parse => "Parse",
            DiagnosticPhase::Semantic => "Semantic",
            DiagnosticPhase::OBIR => "OBIR",
            DiagnosticPhase::Runtime => "Runtime",
        }
    }
}

#[derive(Debug, Clone)]
pub struct CompilerDiagnostic {
    pub phase: DiagnosticPhase,
    pub message: String,
    pub filename: String,
    pub line: usize,
    pub column: usize,
    pub source_line: Option<String>,
}

impl CompilerDiagnostic {
    pub fn new(
        phase: DiagnosticPhase,
        message: impl Into<String>,
        filename: impl Into<String>,
        line: usize,
        column: usize,
        source_line: Option<String>,
    ) -> Self {
        Self {
            phase,
            message: message.into(),
            filename: filename.into(),
            line: line.max(1),
            column: column.max(1),
            source_line,
        }
    }

    pub fn format_cli(&self) -> String {
        let mut out = format!(
            "[{}] {}:{}:{}: {}",
            self.phase.tag(),
            self.filename,
            self.line,
            self.column,
            self.message
        );
        if let Some(ref src) = self.source_line {
            if !src.is_empty() {
                out.push_str(&format!("\n    {} | {}", self.line, src));
                let pad = " ".repeat(self.column.saturating_sub(1));
                let line_digits = self.line.to_string().len();
                let gutter_pad = " ".repeat(line_digits);
                out.push_str(&format!("\n    {} | {}^", gutter_pad, pad));
            }
        }
        out
    }

    pub fn to_json(&self) -> String {
        format!(
            "{{\"stage\":\"{}\",\"message\":\"{}\",\"filename\":\"{}\",\"line\":{},\"column\":{},\"formatted\":\"{}\"}}",
            self.phase.stage_name(),
            json_escape(&self.message),
            json_escape(&self.filename),
            self.line,
            self.column,
            json_escape(&self.format_cli())
        )
    }
}

impl fmt::Display for CompilerDiagnostic {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.format_cli())
    }
}

pub fn json_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 8);
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out
}
