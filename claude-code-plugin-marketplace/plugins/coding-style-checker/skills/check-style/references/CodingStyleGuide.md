# Unity C# Coding Style Guide

Apply ALL rules in this document when writing or editing C# code in Unity projects.

---

## 1. Naming Conventions

### PascalCase — classes, methods, enums, public fields/properties, namespaces

```csharp
namespace MyGame.Combat
{
    public class EnemyController
    {
        public int MaxHealth;
        public float AttackRange { get; set; }
        public void TakeDamage(int amount) { }
    }

    public enum EnemyState
    {
        Idle = 0,       // enum values MUST have explicit integers
        Patrol = 1,
        Attack = 2,
        Dead = 3,       // trailing comma on last element
    }
}
```

### camelCase — local variables, parameters, private/protected/internal fields and properties

```csharp
public class WeaponSystem : MonoBehaviour
{
    private int currentAmmo;
    protected float baseDamage;
    internal Transform muzzlePoint;
    private bool canFire => currentAmmo > 0 && !isReloading;

    [SerializeField]
    private GameObject bulletPrefab;

    public void Fire(float chargeTime)          // parameter: camelCase
    {
        float finalDamage = baseDamage * chargeTime;  // local: camelCase
    }
}
```

### const — ALL_CAPS with underscores

```csharp
public const int MAX_PLAYERS = 4;
private const float MAX_HEALTH = 100f;
```

### static / readonly — follow normal access rules (PascalCase if public, camelCase if private), NOT affected by static/readonly

```csharp
public static readonly float DefaultGravity = 9.8f;
private static readonly Vector3 spawnOffset = new Vector3(0, 1, 0);
```

### Acronyms — treat as a single word

```csharp
// Correct              // Wrong
public string PlayerId;    // PlayerID
public void ConnectToRpc() // ConnectToRPC
public class HttpRequest   // HTTPRequest
private string npcName;    // NPCName
private int uiLayer;       // UILayer
```

### Interfaces — prefix with `I`

```csharp
public interface IDamageable { void TakeDamage(int amount); }
public interface IPoolable { void OnSpawn(); void OnDespawn(); }
```

---

## 2. File Organization

- File and directory names: **PascalCase**

---

## 3. Code Organization

### Modifier order

`public` > `protected` > `internal` > `private` > `new` > `abstract` > `virtual` > `override` > `sealed` > `static` > `readonly` > `extern` > `unsafe` > `volatile` > `async`

### `using` declarations — outside namespace, `System` first

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;
using MyGame.Combat;        // custom namespaces last

namespace MyGame.Player { }
```

### Class member ordering (top to bottom)

1. **Nested types** (enums, delegates, events, nested classes)
2. **Static / const / readonly fields**
3. **Fields and properties** (public > internal > protected > private; `[SerializeField]` private fields grouped with fields)
4. **Constructors / Unity lifecycle** (Awake, OnDestroy, etc.)
5. **Methods** (public > internal > protected > private)

### Access modifier ordering within each group

`public` > `internal` > `protected internal` > `protected` > `private`

### Section comments — use banner style

```csharp
// ==================== 常量 ====================
// ==================== 字段 ====================
// ==================== 方法 ====================
```

---

## 4. Formatting Rules

### Indentation & line length

- **4 spaces** per indent level (tab width = 4 is acceptable)
- **Max 160 characters** per line

### Braces

- Opening brace on **new line** for classes, methods, and control structures
- `else` / `else if` on same line as closing brace: `} else {`
- Single-statement `if`, `foreach`, `for` MAY omit braces if kept on one line

```csharp
if (amount <= 0)
    return;

if (health <= 0)
    Die();
```

### Spacing

- Space after `if`, `for`, `while`, `foreach`, `switch`
- Space after commas
- No space inside parentheses: `Calculate(a, b)` not `Calculate( a, b )`
- No space between unary operator and operand: `!isAlive`, `health--`
- Spaces around binary operators: `a + b`, `x > 0 && y < 10`

### One statement per line

### Long parameter lists — wrap with alignment or 4-space indent

```csharp
// Option A: align to first parameter
public void CreateProjectile(Vector3 startPosition,
                             Vector3 direction,
                             float speed,
                             int damage) { }

// Option B: all params on new lines, 4-space indent
public void SpawnEnemy(
    EnemyType enemyType,
    Vector3 spawnPosition,
    Quaternion spawnRotation,
    Transform parentTransform) { }
```

### Long boolean expressions — break before operator

```csharp
bool canAttack = currentWeapon != null
    && currentWeapon.HasAmmo
    && !isReloading
    && Time.time >= lastAttackTime + attackCooldown;
```

### Attributes — each on its own line

```csharp
[Header("Movement")]
[SerializeField]
[Range(0f, 20f)]
private float moveSpeed = 5f;
```

---

## 5. C# Best Practices

### Constants — prefer `const`, use `readonly` when `const` is not possible. Always replace magic numbers.

```csharp
// Good
private const float JUMP_FORCE = 10f;
rigidbody.AddForce(Vector3.up * JUMP_FORCE);

// Bad - magic number
rigidbody.AddForce(Vector3.up * 10f);
```

### Collections

- Input parameters: use the strictest type (`IReadOnlyList<T>`, `IEnumerable<T>`)
- Output transferring ownership: `IList<T>` returning a copy
- Output without ownership transfer: `IReadOnlyList<T>`
- Public variables / dynamic size: `List<T>`
- Fixed size known at construction: arrays

### Properties

```csharp
// Single-line read-only -> expression body
public bool IsAlive => health > 0;

// Auto-property with access control
public int Level { get; private set; }

// Complex logic -> block body
public int Health
{
    get => health;
    set
    {
        health = Mathf.Clamp(value, 0, maxHealth);
        OnHealthChanged?.Invoke(health);
    }
}
```

### Structs vs Classes — default to classes. Use structs only for small, value-semantic, short-lived data (e.g., `DamageInfo`, `GridPosition`).

### `var` keyword

- Use when type is obvious: `var player = new PlayerController();`, `var rb = GetComponent<Rigidbody>();`
- Do NOT use for primitives: write `int health = 100;`, `float speed = 5.5f;`, `bool isAlive = true;`
- Do NOT use when return type is unclear: `var result = Calculate();`

### Lambda vs named method

- Simple, single-use -> lambda: `enemies.Sort((a, b) => a.Health.CompareTo(b.Health));`
- Complex or reused -> named method

### LINQ

- Prefer method syntax over query syntax
- Keep LINQ chains short and readable; complex logic -> regular `foreach`
- Avoid `ForEach` with multi-line lambdas

### Delegate invocation — always use `?.Invoke()`

```csharp
// Good
OnHealthChanged?.Invoke(health);

// Bad
if (OnHealthChanged != null) { OnHealthChanged(health); }
```

### Strings

- Prefer interpolation: `$"Player: {name}, Score: {score}"`
- Multiple concatenations -> `StringBuilder`

### `ref` / `out`

- `out` for return values, place last in parameter list
- `ref` only when caller's variable must be mutated
- Use `TryGet` pattern: `public bool TryGetEnemy(int id, out Enemy enemy)`

### Extension methods — only for types you cannot modify (e.g., Unity built-ins). Keep minimal.

### Enums with bool replacement — prefer enums over `bool` parameters for clarity

```csharp
// Good - clear
public enum SpawnBehavior { Normal = 0, Alerted = 1, Sleeping = 2, }
public void Spawn(SpawnBehavior behavior) { }

// Bad - unclear
public void Spawn(bool isAlerted, bool isSleeping) { }
```

### Named arguments — use for clarity when passing multiple same-type parameters

```csharp
SpawnEnemy(position: spawnPoint, health: 100, behavior: SpawnBehavior.Alerted);
```

### Configuration objects — when a method takes many parameters, bundle them

```csharp
public class EnemySpawnConfig
{
    public EnemyType Type = EnemyType.Goblin;
    public int Health = 100;
    public bool HasShield = false;
}
```

### Object initializer syntax — use only for pure data classes, NOT for classes with constructor logic

### Removing items during iteration

```csharp
// Good - RemoveAll for simple conditions
enemies.RemoveAll(e => !e.IsAlive);

// Good - Build new list when side effects needed
var surviving = new List<Enemy>();
foreach (var enemy in enemies) {
    if (enemy.IsAlive) surviving.Add(enemy);
    else SpawnLoot(enemy.Position);
}
enemies = surviving;

// Bad - NEVER remove inside foreach — throws exception
```

---

## 6. Public Method Parameter Validation

ALL public methods MUST validate their parameters before executing logic.

### Rules

1. Check for `null` on reference types (`GameObject`, `Component`, `List`, etc.)
2. Check numeric ranges per business logic (damage >= 0, index in bounds, volume 0-1, etc.)
3. Check `string.IsNullOrEmpty()` for string params
4. Check `Count == 0` for collections
5. On failure: `Debug.LogError("[MethodName] description of error, value: {value}")` then `return`
6. Private methods called only from validated public methods may skip validation
7. Check Log use framework's Logger

```csharp
public void DealDamage(GameObject target, int damage)
{
    if (target == null) {
        Debug.LogError("[DealDamage] target 不能為 null");
        return;
    }
    if (damage < 0) {
        Debug.LogError($"[DealDamage] damage 不能小於 0，當前值：{damage}");
        return;
    }

    var health = target.GetComponent<Health>();
    if (health != null) {
        health.TakeDamage(damage);
    }
}
```
