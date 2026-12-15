"""
Static Ownership, Move, Borrow, and Lifetime Checker for OBSTACLE (Generation 3).

Enforces memory safety at compile time with structured diagnostics:
  - E501: Use-after-move (reading, borrowing, mutating, or releasing a moved `own` value)
  - E502: Use-after-release (accessing a resource after `release`)
  - E503: Double-release (releasing an already-released resource)
  - E504: Conflicting borrows (aliasing XOR mutability: `borrow mut` while borrowed,
          `borrow` while mutably borrowed, or `borrow mut` of an immutable binding)
  - E505: Mutating, moving, or releasing a variable while it has active borrows
  - E506: Dangling borrow escaping function scope (`return borrow local_var`)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from compiler.diagnostics.errors import SemanticError
from compiler.parser.ast_nodes import (
    ASTNode,
    AssignStmt,
    AttemptStmt,
    AwaitExpr,
    BinaryExpr,
    CallExpr,
    CastExpr,
    EngineDecl,
    ExprStmt,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfStmt,
    IndexExpr,
    ListExpr,
    LoopStmt,
    MatchStmt,
    MemberExpr,
    OwnershipExpr,
    Program,
    RaiseStmt,
    RangeExpr,
    ReleaseStmt,
    ReturnStmt,
    SpawnExpr,
    TensorExpr,
    TryPropagateExpr,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)


READ_ONLY_BUILTINS = {
    "print",
    "show",
    "len",
    "str",
    "int",
    "float",
    "bool",
    "typeof",
    "assert_eq",
    "assert_true",
    "is_ok",
    "is_err",
    "is_some",
    "is_none",
    "json_stringify",
}


@dataclass
class BindingState:
    name: str
    mutable: bool
    is_local: bool
    state: str = "alive"  # "alive" | "moved" | "released"
    ownership_kind: str = "value"  # "value" | "owned" | "shared" | "borrow_immut" | "borrow_mut"
    borrowed_from: Optional[str] = None
    borrow_is_mut: bool = False
    immut_borrows: int = 0
    mut_borrows: int = 0
    declared_line: int = 0
    moved_line: int = 0
    released_line: int = 0
    borrowed_line: int = 0

    def clone(self) -> "BindingState":
        return BindingState(
            name=self.name,
            mutable=self.mutable,
            is_local=self.is_local,
            state=self.state,
            ownership_kind=self.ownership_kind,
            borrowed_from=self.borrowed_from,
            borrow_is_mut=self.borrow_is_mut,
            immut_borrows=self.immut_borrows,
            mut_borrows=self.mut_borrows,
            declared_line=self.declared_line,
            moved_line=self.moved_line,
            released_line=self.released_line,
            borrowed_line=self.borrowed_line,
        )


class BorrowScope:
    def __init__(self, parent: Optional["BorrowScope"] = None, is_function_root: bool = False) -> None:
        self.parent = parent
        self.is_function_root = is_function_root
        self.bindings: Dict[str, BindingState] = {}

    def define(self, binding: BindingState) -> None:
        self.bindings[binding.name] = binding

    def resolve(self, name: str) -> Optional[BindingState]:
        if name in self.bindings:
            return self.bindings[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None

    def resolve_with_scope(self, name: str) -> Tuple[Optional[BindingState], Optional["BorrowScope"]]:
        if name in self.bindings:
            return self.bindings[name], self
        if self.parent is not None:
            return self.parent.resolve_with_scope(name)
        return None, None

    def is_local_to_current_fn(self, name: str) -> bool:
        scope: Optional[BorrowScope] = self
        while scope is not None:
            if name in scope.bindings:
                return scope.bindings[name].is_local
            if scope.is_function_root:
                return False
            scope = scope.parent
        return False

    def snapshot(self) -> Dict[int, Dict[str, BindingState]]:
        """Captures full ancestor-chain binding states for branch simulation."""
        snap: Dict[int, Dict[str, BindingState]] = {}
        curr: Optional[BorrowScope] = self
        while curr is not None:
            snap[id(curr)] = {k: v.clone() for k, v in curr.bindings.items()}
            curr = curr.parent
        return snap

    def restore(self, snap: Dict[int, Dict[str, BindingState]]) -> None:
        curr: Optional[BorrowScope] = self
        while curr is not None:
            if id(curr) in snap:
                curr.bindings = {k: v.clone() for k, v in snap[id(curr)].items()}
            curr = curr.parent

    def release_scope_borrows(self) -> None:
        """When exiting a lexical block, end all borrows held by bindings declared in this scope."""
        for b in self.bindings.values():
            if b.state == "alive" and b.borrowed_from is not None:
                target = self.resolve(b.borrowed_from)
                if target is not None:
                    if b.borrow_is_mut:
                        target.mut_borrows = max(0, target.mut_borrows - 1)
                    else:
                        target.immut_borrows = max(0, target.immut_borrows - 1)


class BorrowChecker:
    """Performs static ownership, move, borrow, and lifetime validation over an OBSTACLE AST."""

    def __init__(self, source: str = "", filename: str = "<input>") -> None:
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.in_function: bool = False

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def _error(
        self,
        code: str,
        message: str,
        node: ASTNode,
        suggestion: Optional[str] = None,
    ) -> SemanticError:
        return SemanticError(
            message=message,
            line=node.line,
            column=node.column,
            source_line=self._source_line(node.line),
            filename=self.filename,
            code=code,
            suggestion=suggestion,
        )

    def check(self, program: Program) -> None:
        root_scope = BorrowScope(parent=None, is_function_root=False)
        for stmt in program.statements:
            self._check_stmt(stmt, root_scope)
        root_scope.release_scope_borrows()

    def _root_ident(self, node: ASTNode) -> Optional[str]:
        curr = node
        while isinstance(curr, (MemberExpr, IndexExpr)):
            curr = curr.object_expr
        if isinstance(curr, IdentifierExpr):
            return curr.name
        return None

    def _ensure_alive(self, name: str, node: ASTNode, scope: BorrowScope) -> Optional[BindingState]:
        binding = scope.resolve(name)
        if binding is None:
            return None
        if binding.state == "moved":
            raise self._error(
                "E501",
                f"Use of moved value '{name}' (ownership was moved on line {binding.moved_line})",
                node,
                suggestion=f"Borrow '{name}' with 'borrow {name}' or share it with 'share {name}' instead of moving ownership.",
            )
        if binding.state == "released":
            raise self._error(
                "E502",
                f"Use of released resource '{name}' (released on line {binding.released_line})",
                node,
                suggestion=f"Move all uses of '{name}' before 'release {name}' or allocate a fresh resource.",
            )
        return binding

    def _check_block(self, stmts: List[ASTNode], parent_scope: BorrowScope, is_function_root: bool = False) -> None:
        sub = BorrowScope(parent=parent_scope, is_function_root=is_function_root)
        for s in stmts:
            self._check_stmt(s, sub)
        sub.release_scope_borrows()

    def _check_stmt(self, node: ASTNode, scope: BorrowScope) -> None:
        if isinstance(node, FnDecl):
            fn_scope = BorrowScope(parent=scope, is_function_root=True)
            for p in node.params:
                if p.default_value is not None:
                    self._check_expr(p.default_value, scope, consume_owned=False)
                fn_scope.define(
                    BindingState(
                        name=p.name,
                        mutable=False,
                        is_local=True,
                        ownership_kind="value",
                        declared_line=p.line,
                    )
                )
            prev_in_fn = self.in_function
            self.in_function = True
            try:
                for s in node.body:
                    self._check_stmt(s, fn_scope)
            finally:
                fn_scope.release_scope_borrows()
                self.in_function = prev_in_fn
            return

        if isinstance(node, EngineDecl):
            for prop in node.properties:
                self._check_expr(prop.value, scope, consume_owned=False)
            scope.define(
                BindingState(
                    name=node.name,
                    mutable=True,
                    is_local=self.in_function,
                    ownership_kind="value",
                    declared_line=node.line,
                )
            )
            return

        if isinstance(node, VarDecl):
            if node.is_reassignment:
                self._check_mutation_target(node.name, node, scope)
                self._check_expr(node.initializer, scope, consume_owned=True)
                return

            new_kind = "value"
            borrowed_from: Optional[str] = None
            borrow_is_mut = False

            if isinstance(node.initializer, OwnershipExpr):
                op = node.initializer.op
                operand = node.initializer.operand
                target_name = self._root_ident(operand)
                if op == "own":
                    if target_name is not None:
                        b = self._ensure_alive(target_name, operand, scope)
                        if b is not None:
                            if b.immut_borrows > 0 or b.mut_borrows > 0:
                                raise self._error(
                                    "E505",
                                    f"Cannot move '{target_name}' while it is actively borrowed (borrowed on line {b.borrowed_line})",
                                    node.initializer,
                                    suggestion=f"Wait until borrows of '{target_name}' end (or release them) before moving ownership.",
                                )
                            b.state = "moved"
                            b.moved_line = node.initializer.line
                    else:
                        self._check_expr(operand, scope, consume_owned=True)
                    new_kind = "owned"
                elif op == "borrow":
                    if target_name is not None:
                        b = self._ensure_alive(target_name, operand, scope)
                        if b is not None:
                            if b.mut_borrows > 0:
                                raise self._error(
                                    "E504",
                                    f"Cannot immutably borrow '{target_name}' while it is mutably borrowed (line {b.borrowed_line})",
                                    node.initializer,
                                    suggestion=f"End or release the mutable borrow of '{target_name}' before creating an immutable borrow.",
                                )
                            b.immut_borrows += 1
                            b.borrowed_line = node.initializer.line
                            borrowed_from = target_name
                            borrow_is_mut = False
                    else:
                        self._check_expr(operand, scope, consume_owned=False)
                    new_kind = "borrow_immut"
                elif op == "borrow_mut":
                    if target_name is not None:
                        b = self._ensure_alive(target_name, operand, scope)
                        if b is not None:
                            if not b.mutable:
                                raise self._error(
                                    "E504",
                                    f"Cannot mutably borrow immutable binding '{target_name}'",
                                    node.initializer,
                                    suggestion=f"Declare '{target_name}' with 'change' or 'mut' to allow 'borrow mut {target_name}'.",
                                )
                            if b.mut_borrows > 0 or b.immut_borrows > 0:
                                raise self._error(
                                    "E504",
                                    f"Cannot mutably borrow '{target_name}' while it already has an active borrow (line {b.borrowed_line})",
                                    node.initializer,
                                    suggestion=f"Ensure no other borrows of '{target_name}' are active before taking 'borrow mut'.",
                                )
                            b.mut_borrows += 1
                            b.borrowed_line = node.initializer.line
                            borrowed_from = target_name
                            borrow_is_mut = True
                    else:
                        self._check_expr(operand, scope, consume_owned=False)
                    new_kind = "borrow_mut"
                elif op == "share":
                    if target_name is not None:
                        b = self._ensure_alive(target_name, operand, scope)
                        if b is not None and b.mut_borrows > 0:
                            raise self._error(
                                "E504",
                                f"Cannot create shared reference to '{target_name}' while it is mutably borrowed (line {b.borrowed_line})",
                                node.initializer,
                                suggestion=f"Release the mutable borrow of '{target_name}' before sharing it.",
                            )
                    else:
                        self._check_expr(operand, scope, consume_owned=False)
                    new_kind = "shared"
            else:
                # Moving an already-`own`ed binding by direct assignment (`store b = a`) transfers ownership!
                if isinstance(node.initializer, IdentifierExpr):
                    src = self._ensure_alive(node.initializer.name, node.initializer, scope)
                    if src is not None and src.ownership_kind == "owned":
                        if src.immut_borrows > 0 or src.mut_borrows > 0:
                            raise self._error(
                                "E505",
                                f"Cannot move owned value '{src.name}' while it is actively borrowed (line {src.borrowed_line})",
                                node.initializer,
                                suggestion=f"Use 'borrow {src.name}' to read without moving, or end active borrows first.",
                            )
                        src.state = "moved"
                        src.moved_line = node.initializer.line
                        new_kind = "owned"
                    elif src is not None and src.ownership_kind == "shared":
                        new_kind = "shared"
                else:
                    self._check_expr(node.initializer, scope, consume_owned=True)

            scope.define(
                BindingState(
                    name=node.name,
                    mutable=node.mutable or borrow_is_mut,
                    is_local=self.in_function,
                    ownership_kind=new_kind,
                    borrowed_from=borrowed_from,
                    borrow_is_mut=borrow_is_mut,
                    declared_line=node.line,
                )
            )
            return

        if isinstance(node, AssignStmt):
            target_name = self._root_ident(node.target)
            if target_name is not None:
                self._check_mutation_target(target_name, node, scope)
            if isinstance(node.target, IndexExpr):
                self._check_expr(node.target.index_expr, scope, consume_owned=False)
            self._check_expr(node.value, scope, consume_owned=True)
            return

        if isinstance(node, ReleaseStmt):
            target_name = self._root_ident(node.target)
            if target_name is None:
                self._check_expr(node.target, scope, consume_owned=False)
                return
            b = scope.resolve(target_name)
            if b is None:
                return
            if b.state == "moved":
                raise self._error(
                    "E501",
                    f"Cannot release moved value '{target_name}' (already moved on line {b.moved_line})",
                    node,
                    suggestion=f"Ownership of '{target_name}' was already transferred; release the new owner instead.",
                )
            if b.state == "released":
                raise self._error(
                    "E503",
                    f"Double release of resource '{target_name}' (already released on line {b.released_line})",
                    node,
                    suggestion=f"Remove the duplicate 'release {target_name}' statement.",
                )
            if b.immut_borrows > 0 or b.mut_borrows > 0:
                raise self._error(
                    "E505",
                    f"Cannot release '{target_name}' while it is still borrowed (borrowed on line {b.borrowed_line})",
                    node,
                    suggestion=f"Release or finish using all borrows of '{target_name}' before releasing it.",
                )
            # If releasing a borrow handle (`release view`), decrement borrow count on its target!
            if b.borrowed_from is not None:
                origin = scope.resolve(b.borrowed_from)
                if origin is not None:
                    if b.borrow_is_mut:
                        origin.mut_borrows = max(0, origin.mut_borrows - 1)
                    else:
                        origin.immut_borrows = max(0, origin.immut_borrows - 1)
            b.state = "released"
            b.released_line = node.line
            return

        if isinstance(node, IfStmt):
            base_snap = scope.snapshot()
            branch_end_snaps: List[Dict[int, Dict[str, BindingState]]] = []

            for branch in node.branches:
                scope.restore(base_snap)
                self._check_expr(branch.condition, scope, consume_owned=False)
                self._check_block(branch.body, scope)
                branch_end_snaps.append(scope.snapshot())

            if node.else_body is not None:
                scope.restore(base_snap)
                self._check_block(node.else_body, scope)
                branch_end_snaps.append(scope.snapshot())
            else:
                branch_end_snaps.append(base_snap)

            # Conservative merge: if moved/released in ANY branch that executes, mark conservatively
            # only if moved/released in all branches, OR if moved/released without else, restore base
            # unless all branches moved/released. Wait: for safety like Rust, if ANY branch moves or
            # releases a variable, using it afterward is unsafe (potentially moved/released)!
            scope.restore(base_snap)
            curr: Optional[BorrowScope] = scope
            while curr is not None:
                sid = id(curr)
                for name, b in curr.bindings.items():
                    for bsnap in branch_end_snaps:
                        other = bsnap.get(sid, {}).get(name)
                        if other is not None and other.state in ("moved", "released") and b.state == "alive":
                            b.state = other.state
                            b.moved_line = other.moved_line
                            b.released_line = other.released_line
                curr = curr.parent
            return

        if isinstance(node, ForStmt):
            self._check_expr(node.iterable, scope, consume_owned=False)
            loop_scope = BorrowScope(parent=scope)
            loop_scope.define(
                BindingState(
                    name=node.iterator_name,
                    mutable=False,
                    is_local=self.in_function,
                    ownership_kind="value",
                    declared_line=node.line,
                )
            )
            for s in node.body:
                self._check_stmt(s, loop_scope)
            loop_scope.release_scope_borrows()
            return

        if isinstance(node, WhileStmt):
            self._check_expr(node.condition, scope, consume_owned=False)
            self._check_block(node.body, scope)
            return

        if isinstance(node, LoopStmt):
            if node.count_expr is not None:
                self._check_expr(node.count_expr, scope, consume_owned=False)
            self._check_block(node.body, scope)
            return

        if isinstance(node, MatchStmt):
            self._check_expr(node.subject, scope, consume_owned=False)
            base_snap = scope.snapshot()
            for arm in node.arms:
                scope.restore(base_snap)
                if arm.pattern is not None:
                    self._check_expr(arm.pattern, scope, consume_owned=False)
                self._check_block(arm.body, scope)
            scope.restore(base_snap)
            return

        if isinstance(node, AttemptStmt):
            self._check_block(node.try_body, scope)
            if node.rescue_body is not None:
                r_scope = BorrowScope(parent=scope)
                if node.rescue_var:
                    r_scope.define(
                        BindingState(
                            name=node.rescue_var,
                            mutable=False,
                            is_local=self.in_function,
                            ownership_kind="value",
                            declared_line=node.line,
                        )
                    )
                for s in node.rescue_body:
                    self._check_stmt(s, r_scope)
                r_scope.release_scope_borrows()
            if node.ensure_body is not None:
                self._check_block(node.ensure_body, scope)
            return

        if isinstance(node, RaiseStmt):
            self._check_expr(node.message_expr, scope, consume_owned=False)
            return

        if isinstance(node, ReturnStmt):
            if node.value is not None:
                self._check_return_escape(node.value, node, scope)
                self._check_expr(node.value, scope, consume_owned=True)
            return

        if isinstance(node, ExprStmt):
            self._check_expr(node.expression, scope, consume_owned=True)
            return

    def _check_return_escape(self, expr: ASTNode, ret_stmt: ReturnStmt, scope: BorrowScope) -> None:
        if not self.in_function:
            return
        if isinstance(expr, OwnershipExpr) and expr.op in ("borrow", "borrow_mut"):
            target_name = self._root_ident(expr.operand)
            if target_name is not None and scope.is_local_to_current_fn(target_name):
                raise self._error(
                    "E506",
                    f"Cannot return borrow of local variable '{target_name}' because it would dangle after the function returns",
                    ret_stmt,
                    suggestion=f"Return ownership with 'return own {target_name}' or return an owned value directly.",
                )
        elif isinstance(expr, IdentifierExpr):
            b = scope.resolve(expr.name)
            if b is not None and b.borrowed_from is not None and scope.is_local_to_current_fn(b.borrowed_from):
                raise self._error(
                    "E506",
                    f"Cannot return borrowed reference '{expr.name}' (borrows local variable '{b.borrowed_from}') because it would dangle",
                    ret_stmt,
                    suggestion=f"Return an owned copy or transfer ownership of '{b.borrowed_from}' instead of returning a local borrow.",
                )

    def _check_mutation_target(self, target_name: str, node: ASTNode, scope: BorrowScope) -> None:
        b = self._ensure_alive(target_name, node, scope)
        if b is None:
            return
        if b.immut_borrows > 0 or b.mut_borrows > 0:
            raise self._error(
                "E505",
                f"Cannot mutate '{target_name}' while it is actively borrowed (borrowed on line {b.borrowed_line})",
                node,
                suggestion=f"Wait until borrows of '{target_name}' go out of scope (or release them) before mutating '{target_name}'.",
            )

    def _check_expr(self, expr: ASTNode, scope: BorrowScope, consume_owned: bool = False) -> None:
        if isinstance(expr, IdentifierExpr):
            b = self._ensure_alive(expr.name, expr, scope)
            if b is not None and b.mut_borrows > 0:
                raise self._error(
                    "E504",
                    f"Cannot read '{expr.name}' while it is exclusively borrowed with 'borrow mut' (line {b.borrowed_line})",
                    expr,
                    suggestion=f"Read through the mutable borrow or release it before reading '{expr.name}'.",
                )
            return

        if isinstance(expr, OwnershipExpr):
            target_name = self._root_ident(expr.operand)
            if expr.op == "own":
                if target_name is not None:
                    b = self._ensure_alive(target_name, expr.operand, scope)
                    if b is not None:
                        if b.immut_borrows > 0 or b.mut_borrows > 0:
                            raise self._error(
                                "E505",
                                f"Cannot move '{target_name}' while it is actively borrowed (line {b.borrowed_line})",
                                expr,
                                suggestion=f"End active borrows of '{target_name}' before transferring ownership.",
                            )
                        b.state = "moved"
                        b.moved_line = expr.line
                else:
                    self._check_expr(expr.operand, scope, consume_owned=True)
                return

            if expr.op == "borrow":
                if target_name is not None:
                    b = self._ensure_alive(target_name, expr.operand, scope)
                    if b is not None and b.mut_borrows > 0:
                        raise self._error(
                            "E504",
                            f"Cannot immutably borrow '{target_name}' while it is mutably borrowed (line {b.borrowed_line})",
                            expr,
                            suggestion=f"End the mutable borrow of '{target_name}' first.",
                        )
                else:
                    self._check_expr(expr.operand, scope, consume_owned=False)
                return

            if expr.op == "borrow_mut":
                if target_name is not None:
                    b = self._ensure_alive(target_name, expr.operand, scope)
                    if b is not None:
                        if not b.mutable:
                            raise self._error(
                                "E504",
                                f"Cannot mutably borrow immutable binding '{target_name}'",
                                expr,
                                suggestion=f"Declare '{target_name}' with 'change' or 'mut'.",
                            )
                        if b.mut_borrows > 0 or b.immut_borrows > 0:
                            raise self._error(
                                "E504",
                                f"Cannot mutably borrow '{target_name}' while it already has an active borrow (line {b.borrowed_line})",
                                expr,
                                suggestion=f"Ensure no other borrows of '{target_name}' exist at this point.",
                            )
                else:
                    self._check_expr(expr.operand, scope, consume_owned=False)
                return

            if expr.op == "share":
                if target_name is not None:
                    b = self._ensure_alive(target_name, expr.operand, scope)
                    if b is not None and b.mut_borrows > 0:
                        raise self._error(
                            "E504",
                            f"Cannot share '{target_name}' while it is mutably borrowed (line {b.borrowed_line})",
                            expr,
                        )
                else:
                    self._check_expr(expr.operand, scope, consume_owned=False)
                return

        if isinstance(expr, CallExpr):
            self._check_expr(expr.callee, scope, consume_owned=False)
            is_read_only = isinstance(expr.callee, IdentifierExpr) and expr.callee.name in READ_ONLY_BUILTINS
            # Check for conflicting temporary borrows in the same call: e.g. foo(borrow mut x, borrow x)
            temp_immut: Dict[str, int] = {}
            temp_mut: Dict[str, int] = {}
            for arg in expr.args:
                if isinstance(arg.value, OwnershipExpr) and arg.value.op in ("borrow", "borrow_mut"):
                    tname = self._root_ident(arg.value.operand)
                    self._check_expr(arg.value, scope, consume_owned=False)
                    if tname is not None:
                        if arg.value.op == "borrow_mut":
                            if tname in temp_mut or tname in temp_immut:
                                raise self._error(
                                    "E504",
                                    f"Conflicting simultaneous borrow of '{tname}' in call arguments",
                                    arg.value,
                                    suggestion=f"Pass '{tname}' mutably at most once per call.",
                                )
                            temp_mut[tname] = arg.value.line
                        else:
                            if tname in temp_mut:
                                raise self._error(
                                    "E504",
                                    f"Cannot immutably borrow '{tname}' in the same call as a mutable borrow",
                                    arg.value,
                                    suggestion=f"Avoid passing both 'borrow mut {tname}' and 'borrow {tname}' together.",
                                )
                            temp_immut[tname] = arg.value.line
                elif (
                    not is_read_only
                    and isinstance(arg.value, IdentifierExpr)
                ):
                    b = self._ensure_alive(arg.value.name, arg.value, scope)
                    if b is not None and b.ownership_kind == "owned":
                        if b.immut_borrows > 0 or b.mut_borrows > 0:
                            raise self._error(
                                "E505",
                                f"Cannot move owned value '{b.name}' into call while it is actively borrowed (line {b.borrowed_line})",
                                arg.value,
                                suggestion=f"Pass 'borrow {b.name}' instead of moving '{b.name}'.",
                            )
                        b.state = "moved"
                        b.moved_line = arg.value.line
                else:
                    self._check_expr(arg.value, scope, consume_owned=False)
            return

        if isinstance(expr, BinaryExpr):
            self._check_expr(expr.left, scope, consume_owned=False)
            self._check_expr(expr.right, scope, consume_owned=False)
            return

        if isinstance(expr, UnaryExpr):
            self._check_expr(expr.operand, scope, consume_owned=False)
            return

        if isinstance(expr, RangeExpr):
            self._check_expr(expr.start, scope, consume_owned=False)
            self._check_expr(expr.end, scope, consume_owned=False)
            return

        if isinstance(expr, CastExpr):
            self._check_expr(expr.expr, scope, consume_owned=False)
            return

        if isinstance(expr, TryPropagateExpr):
            self._check_expr(expr.expr, scope, consume_owned=False)
            return

        if isinstance(expr, SpawnExpr):
            self._check_expr(expr.expr, scope, consume_owned=False)
            return

        if isinstance(expr, AwaitExpr):
            self._check_expr(expr.expr, scope, consume_owned=False)
            return

        if isinstance(expr, MemberExpr):
            self._check_expr(expr.object_expr, scope, consume_owned=False)
            return

        if isinstance(expr, IndexExpr):
            self._check_expr(expr.object_expr, scope, consume_owned=False)
            self._check_expr(expr.index_expr, scope, consume_owned=False)
            return

        if isinstance(expr, ListExpr):
            for el in expr.elements:
                self._check_expr(el, scope, consume_owned=False)
            return

        if isinstance(expr, TensorExpr):
            self._check_expr(expr.data_expr, scope, consume_owned=False)
            return
