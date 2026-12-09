# OBSTACLE Formal Grammar Specification (`GRAMMAR.md`)

This document specifies the formal Extended Backus-Naur Form (EBNF) grammar and lexical indentation rules implemented by the OBSTACLE v0.1.0 Lexer (`Obstacle/compiler/lexer/lexer.py`) and Parser (`Obstacle/compiler/parser/parser.py`).

---

## 1. Lexical Structure & Indentation Rules

### 1.1 Significant Whitespace (`INDENT` / `DEDENT`)

OBSTACLE uses an indentation stack initialized to `[0]`:

1. Blank lines (containing only spaces/tabs or a `#` comment) are ignored and **never** emit `INDENT`, `DEDENT`, or `NEWLINE` tokens.
2. At the start of every non-empty logical line, the lexer counts leading spaces (`\t` advances to the next multiple of 4 columns).
3. If `indent > stack[-1]`, the new column level is pushed onto the stack and an `INDENT` token is emitted.
4. If `indent < stack[-1]`, levels are popped and a `DEDENT` token is emitted for each popped level until `stack[-1] == indent`. If `indent` does not match any existing level on the stack, a `[LexerError] Inconsistent indentation` diagnostic is raised with exact line and column coordinates.
5. At `EOF`, all remaining indentation levels above `0` are popped, emitting corresponding `DEDENT` tokens before `EOF`.

### 1.2 Keywords

```text
module   import   fn       let      mut
return   if       elif     else     for
in       while    break    continue struct
model    true     false    and      or
not      Int      Float    Bool     String
Void     Tensor   List     Any
```

### 1.3 Literals & Identifiers

```ebnf
Identifier     ::= (Letter | "_") { Letter | Digit | "_" } ;
IntLiteral     ::= Digit { Digit } ;
FloatLiteral   ::= Digit { Digit } "." Digit { Digit } ;
StringLiteral  ::= '"' { Character | EscapeSequence } '"'
                 | "'" { Character | EscapeSequence } "'" ;
BoolLiteral    ::= "true" | "false" ;
```

---

## 2. Syntactic Grammar (EBNF)

```ebnf
Program        ::= { NEWLINE }
                   [ ModuleDecl ]
                   { TopLevelItem }
                   EOF ;

ModuleDecl     ::= "module" Identifier NEWLINE ;

TopLevelItem   ::= ImportStmt
                 | StructDecl
                 | ModelDecl
                 | FunctionDecl
                 | Statement ;

ImportStmt     ::= "import" Identifier { "." Identifier } NEWLINE ;

StructDecl     ::= "struct" Identifier ":" NEWLINE
                   INDENT { FieldDecl } DEDENT ;

ModelDecl      ::= "model" Identifier ":" NEWLINE
                   INDENT { FieldDecl | FunctionDecl } DEDENT ;

FieldDecl      ::= [ "let" | "mut" ] Identifier ":" TypeExpr [ "=" Expression ] NEWLINE ;

FunctionDecl   ::= "fn" Identifier "(" [ ParamList ] ")" [ "->" TypeExpr ] ":" NEWLINE
                   Block ;

ParamList      ::= Param { "," Param } ;
Param          ::= Identifier ":" TypeExpr ;

TypeExpr       ::= BaseType [ "[" TypeExpr "]" ] ;
BaseType       ::= "Int" | "Float" | "Bool" | "String" | "Void"
                 | "Tensor" | "List" | "Any" | Identifier ;

Block          ::= INDENT { Statement } DEDENT ;

Statement      ::= VarDeclStmt
                 | ReturnStmt
                 | BreakStmt
                 | ContinueStmt
                 | IfStmt
                 | ForStmt
                 | WhileStmt
                 | AssignOrExprStmt ;

VarDeclStmt    ::= ( "let" | "mut" ) Identifier [ ":" TypeExpr ] "=" Expression NEWLINE ;

ReturnStmt     ::= "return" [ Expression ] NEWLINE ;
BreakStmt      ::= "break" NEWLINE ;
ContinueStmt   ::= "continue" NEWLINE ;

IfStmt         ::= "if" Expression ":" NEWLINE Block
                   { "elif" Expression ":" NEWLINE Block }
                   [ "else" ":" NEWLINE Block ] ;

ForStmt        ::= "for" Identifier "in" Expression ":" NEWLINE Block ;

WhileStmt      ::= "while" Expression ":" NEWLINE Block ;

AssignOrExprStmt ::= Expression [ ( "=" | "+=" | "-=" | "*=" | "/=" ) Expression ] NEWLINE ;
```

---

## 3. Expression Hierarchy (Precedence Climbing)

```ebnf
Expression     ::= LogicalOrExpr ;

LogicalOrExpr  ::= LogicalAndExpr { "or" LogicalAndExpr } ;
LogicalAndExpr ::= EqualityExpr { "and" EqualityExpr } ;
EqualityExpr   ::= ComparisonExpr { ( "==" | "!=" ) ComparisonExpr } ;
ComparisonExpr ::= AdditiveExpr { ( "<" | "<=" | ">" | ">=" ) AdditiveExpr } ;
AdditiveExpr   ::= MultiplicativeExpr { ( "+" | "-" ) MultiplicativeExpr } ;
MultiplicativeExpr ::= UnaryExpr { ( "*" | "/" | "%" | "@" ) UnaryExpr } ;

UnaryExpr      ::= ( "-" | "not" ) UnaryExpr
                 | PostfixExpr ;

PostfixExpr    ::= PrimaryExpr { CallSuffix | IndexSuffix | MemberSuffix } ;
CallSuffix     ::= "(" [ ArgumentList ] ")" ;
IndexSuffix    ::= "[" Expression "]" ;
MemberSuffix   ::= "." Identifier ;

ArgumentList   ::= Expression { "," Expression } ;

PrimaryExpr    ::= IntLiteral
                 | FloatLiteral
                 | StringLiteral
                 | BoolLiteral
                 | Identifier
                 | ListLiteral
                 | "(" Expression ")" ;

ListLiteral    ::= "[" [ Expression { "," Expression } ] "]" ;
```
