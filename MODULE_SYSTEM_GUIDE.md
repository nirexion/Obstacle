# OBSTACLE Multi-File Module System Guide (`MODULE_SYSTEM_GUIDE.md`)

The **OBSTACLE Module System** (`Obstacle/compiler/modules/resolver.py`) enables multi-file `.obs` project compilation, deterministic module resolution, cross-module static type checking, and circular dependency detection.

---

## 1. Syntax

Every `.obs` file can declare a module header and import other `.obs` modules:

```obstacle
# File: math_utils.obs
module MathUtils

type LinearLayer:
    weight: Int
    bias: Int

fn apply_layer(layer: LinearLayer, x: Int) -> Int:
    return layer.weight * x + layer.bias

fn cube(n: Int) -> Int:
    return n * n * n
```

```obstacle
# File: main_project.obs
module MainProject

import math_utils

fn main() -> Void:
    let layer: LinearLayer = LinearLayer(4, 10)
    let out1: Int = apply_layer(layer, 5)
    let out2: Int = math_utils.cube(3)
    print("Layer output: " + str(out1))
    print("Cube output: " + str(out2))

main()
```

### Supported Import Forms
- **Identifier / Dotted Path**: `import math_utils` (resolves `math_utils.obs`) or `import geometry.vectors` (resolves `geometry/vectors.obs` or `geometry.vectors.obs`).
- **Explicit File Path**: `import "lib/math_utils.obs"`.

### Unqualified & Qualified Access
Imported functions, types, and top-level constants can be referenced either:
- **Unqualified**: `apply_layer(layer, 5)`
- **Module-Qualified**: `math_utils.cube(3)` or `MathUtils.cube(3)`

---

## 2. Module Resolution & Topological Linking

When you run `obs check`, `obs build`, `obs run`, or `obs debug` on an entry `.obs` file containing `import` statements:

1. **Resolution**: `ModuleResolver` searches the directory of the importing `.obs` file and configured project search paths.
2. **DFS Cycle Detection**: While traversing the import graph, `ModuleResolver` tracks the active recursion stack. If a cycle (`A -> B -> A`) is encountered, compilation halts immediately with a source-mapped `[SemanticError]`:
   ```text
   [SemanticError] beta.obs:2:1: Circular import dependency detected: alpha.obs -> beta.obs -> alpha.obs
   ```
3. **Per-Module & Project-Wide Static Type Checking**: Each dependency is parsed and type-checked in topological order (leaf dependencies first, entry module last). Calling an imported function with incompatible argument types produces a compile-time `[SemanticError]`.
4. **Symbol Collision Detection**: If two modules in the dependency graph declare conflicting top-level functions, types, or global variables with the same name, `ModuleResolver` reports a `[SemanticError] Symbol collision`.
5. **Unified OBIR Emission**: Top-level declarations from all resolved modules are linked in topological order into a single validated `.obir` module (`OBIR v0.1.0`), preserving 100% compatibility with the OBIR Virtual Machine.

---

## 3. Running and Building Multi-File Projects

```bash
# Type-check a multi-file project
obs check Obstacle/examples/multifile/main_project.obs

# Build a multi-file project into a single standalone .obir file
obs build Obstacle/examples/multifile/main_project.obs -o /tmp/main_project.obir

# Execute the multi-file project directly or via its compiled .obir artifact
obs run Obstacle/examples/multifile/main_project.obs
obs run /tmp/main_project.obir
```

---

## 4. Verifying the Module System

```bash
PYTHONPATH=Obstacle python3 -m unittest Obstacle/tests/test_modules.py -v
```
