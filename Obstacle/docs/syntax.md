# OBSTACLE Syntax Reference

## 1. Hello World (`hello.obs`)

```obstacle
module HelloWorld

fn main() -> Void:
    let name: String = "OBSTACLE"
    print("Welcome to " + name)

main()
```

## 2. Immutable & Mutable Bindings

```obstacle
let name: String = "Nirexion"
let age: Int = 19
let active: Bool = true

mut score: Int = 100
score = score + 50
```

## 3. Function Definitions & Recursion

```obstacle
fn factorial(n: Int) -> Int:
    if n <= 1:
        return 1

    return n * factorial(n - 1)

print(factorial(5))
```

## 4. Loops & Ranges

```obstacle
for i in range(5):
    print(i)

mut counter: Int = 3
while counter > 0:
    counter = counter - 1
```

## 5. Custom Types (`type`)

```obstacle
type User:
    name: String
    age: Int

let u: User = User("Nirexion", 19)
print(u.name)
```

## 6. Tensor & AI-Native Syntax

```obstacle
let weights: Tensor = tensor([1.5, 2.0, 3.5])
let bias: Tensor = tensor([0.5, 0.5, 0.5])
let output: Tensor = weights + bias
print(output)
```
