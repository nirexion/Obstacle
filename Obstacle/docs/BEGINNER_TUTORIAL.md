# Learn OBSTACLE — Beginner to Developer Tutorial (Generation 2)

Welcome to **OBSTACLE** (`.obs`), a general-purpose programming language designed to be easy to read on day one and reliable enough to scale to production tools, libraries, simulations, and AI systems.

Every code example in this guide lives in `Obstacle/examples/tutorial/` and is verified by the automated test suite (`Obstacle/tests/test_universal_evolution.py`).

---

## Quick Start

Run any `.obs` program with the OBSTACLE CLI:

```bash
PYTHONPATH=Obstacle python3 Obstacle/cli/obs.py run Obstacle/examples/tutorial/01_hello.obs
```

Check your toolchain or start an interactive session:

```bash
PYTHONPATH=Obstacle python3 Obstacle/cli/obs.py doctor
PYTHONPATH=Obstacle python3 Obstacle/cli/obs.py repl
PYTHONPATH=Obstacle python3 Obstacle/cli/obs.py new my_first_app
```

---

## Level 1: Foundations

### Lesson 1 — Hello World (`01_hello.obs`)

```obs
show("Hello, OBSTACLE!")
show("Welcome to universal programming.")
```

Expected output:

```text
Hello, OBSTACLE!
Welcome to universal programming.
```

> `show(...)` and `print(...)` both print values to the console.

### Lesson 2 — Variables, Constants, and Explicit Conversions (`02_variables_and_types.obs`)

OBSTACLE makes mutability explicit so accidental bugs are caught before your program runs:

- `store` (or `let`): **immutable** value — cannot be reassigned.
- `change` (or `mut`): **mutable** value — can be updated later.
- `seal`: immutable **constant**.

```obs
store learner = "Maya"
seal MAX_LEVEL: Int = 100
change score: Int = 10

change score += 25
store average = (score as Float64) / 2.0

show("Learner: " + learner)
show("Score: " + str(score) + " / " + str(MAX_LEVEL))
show("Average: " + str(average))
```

Expected output:

```text
Learner: Maya
Score: 35 / 100
Average: 17.5
```

> Tip: Mixing text and numbers with `+` requires `str(...)`. If you forget, the compiler explains why and suggests the exact fix (`E204`).

### Lesson 3 — Decisions and `match` (`03_control_flow.obs`)

Use `when` / `otherwise when` / `otherwise` (or `if` / `elif` / `else`) for branching, and `match` for clean multi-case selection:

```obs
store temperature = 24

when temperature >= 30:
    show("Weather: Hot")
otherwise when temperature >= 18:
    show("Weather: Pleasant")
otherwise:
    show("Weather: Cool")

store grade_code = 2
match grade_code:
    1 => show("Rank: Gold")
    2 => show("Rank: Silver")
    3 => show("Rank: Bronze")
    otherwise => show("Rank: Participant")
```

Expected output:

```text
Weather: Pleasant
Rank: Silver
```

### Lesson 4 — Loops, Ranges, `break`, and `continue` (`04_loops_and_ranges.obs`)

OBSTACLE supports inclusive ranges (`1..=5`), exclusive ranges (`0..5`), `for`, `while`, and counted `loop N:` blocks:

```obs
change total: Int = 0
for n in 1..=5:
    change total += n
show("Sum 1..=5 = " + str(total))

change evens: Int = 0
for n in 1..=10:
    when n % 2 != 0:
        continue
    when n > 8:
        break
    change evens += 1
show("Even numbers up to 8: " + str(evens))

change ticks: Int = 0
loop 3:
    change ticks += 1
show("Counted loop ticks: " + str(ticks))
```

Expected output:

```text
Sum 1..=5 = 15
Even numbers up to 8: 4
Counted loop ticks: 3
```

---

## Level 2: Practical Programming

### Lesson 5 — Actions (Functions), Defaults, and `data` Types (`05_actions_and_data.obs`)

Define reusable functions with `action` (or `fn`), optional default parameters, named arguments, and structured records with `data` (or `type`):

```obs
data Student:
    name: Text
    points: Int

action greet(name: Text, prefix: Text = "Welcome") -> Text:
    return prefix + ", " + name + "!"

action double_points(s: Student) -> Int:
    return s.points * 2

store ada = Student(name = "Ada", points = 45)
show(greet(ada.name))
show(greet(ada.name, prefix = "Hello"))
show("Doubled points: " + str(double_points(ada)))
```

Expected output:

```text
Welcome, Ada!
Hello, Ada!
Doubled points: 90
```

### Lesson 6 — Standard Library, Maps, JSON, and Safe Error Handling (`06_collections_and_errors.obs`)

Import modules from `std.*`, work with `Map` and JSON, propagate `Result` errors cleanly with `?`, and recover from runtime failures with `attempt / rescue / ensure`:

```obs
import std.core
import std.math
import std.text
import std.json

store title = "  hello obstacle world  "
show("Slug: " + slugify(title))
show("Words: " + str(word_count(title)))
show("Factorial 5: " + str(factorial(5)))

change scores = map_new()
map_set(scores, "ada", 98)
map_set(scores, "linus", 92)
show("Ada score: " + str(map_get(scores, "ada")))
show("JSON: " + to_json(scores))

action compute_ratio(a: Float64, b: Float64) -> Result:
    store ratio = safe_divide(a, b)?
    return Ok(ratio * 100.0)

store ok_res = compute_ratio(3.0, 4.0)
store err_res = compute_ratio(3.0, 0.0)
show("Ratio OK: " + str(expect_ok(ok_res, 0.0)))
show("Ratio Err fallback: " + str(expect_ok(err_res, -1.0)))

attempt:
    raise "Simulated network timeout"
rescue err:
    show("Rescued error: " + err.message)
ensure:
    show("Cleanup complete")
```

Expected output:

```text
Slug: hello-obstacle-world
Words: 3
Factorial 5: 120
Ada score: 98
JSON: {"ada": 98, "linus": 92}
Ratio OK: 75.0
Ratio Err fallback: -1.0
Rescued error: Simulated network timeout
Cleanup complete
```

---

## Next Steps

- Run `obs new my_app` to scaffold a multi-file project with `obstacle.toml` and automated tests.
- Inspect the OBIR bytecode emitted for any program with `obs inspect <file.obs>`.
- Step through execution line-by-line with `obs debug <file.obs>`.
- Read `Obstacle/docs/UNIVERSAL_EVOLUTION_AUDIT.md` for the full architectural roadmap.
