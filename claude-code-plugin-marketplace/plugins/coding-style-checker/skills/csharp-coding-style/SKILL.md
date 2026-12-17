---
name: csharp-coding-style
description: "在 Unity／C# 專案寫或改任何 .cs 程式碼之前先讀，不需要使用者點名 coding style。涵蓋團隊 C# 規範：命名、using 與成員排序、大括號與縮排、Attribute、enum、var、集合型別、委派呼叫、public 方法參數驗證。使用者要新增、修改、重構或產生 C# 程式碼，或問「這樣寫合不合規範」時觸發。"
---

# 團隊 C# 規範（寫 code 前讀）

寫出來的每一行 .cs 都要符合下面的規則。完整版在 [CodingStyleGuide.md](../check-style/references/CodingStyleGuide.md)，編輯器設定在 [.editorconfig](../check-style/references/.editorconfig)；兩者衝突時以 CodingStyleGuide.md 為準。寫完檔案後 hook 會做機械式檢查，違規會回報給你，修正後再繼續。

## 命名

- 類別、方法、enum、public 欄位與屬性、namespace：PascalCase。
- 區域變數、參數、private／protected／internal 欄位與屬性：camelCase，不加底線前綴。`[SerializeField] private` 欄位也是 camelCase。
- const：ALL_CAPS 加底線，例如 `MAX_PLAYERS`。static／readonly 不影響命名，照 public／private 規則。
- 縮寫當一個單字：`PlayerId`、`HttpRequest`、`npcName`，不是 `PlayerID`、`HTTPRequest`。
- 介面加 `I` 前綴。檔案與資料夾名 PascalCase。

## 檔案與成員排序

- `using` 放在 namespace 外面，`System` 開頭的在最前，自家 namespace 最後。
- 修飾詞順序：`public` > `protected` > `internal` > `private` > `new` > `abstract` > `virtual` > `override` > `sealed` > `static` > `readonly` > `extern` > `unsafe` > `volatile` > `async`。
- 類別成員由上而下：巢狀型別 → static／const／readonly 欄位 → 欄位與屬性 → 建構子與 Unity 生命週期 → 方法。每一組內 public > internal > protected > private。
- 分段用 banner 註解：`// ==================== 方法 ====================`。

## 格式

- 4 個空格縮排，每行最多 160 字元，一行一個敘述。
- 類別、方法、控制結構的左大括號換到下一行；`else` 接在 `}` 後同一行。單一敘述的 `if`／`for`／`foreach` 可以不加大括號，敘述縮排寫在下一行，例如 `if (amount <= 0)` 換行 `return;`。
- `if`、`for`、`while`、`foreach`、`switch` 後面一個空格；逗號後一個空格；括號內側不留空格；二元運算子兩側留空格；單元運算子不留。
- 參數太長：對齊第一個參數，或全部換行縮排 4 格。長的布林運算式在運算子前換行。
- Attribute 各自獨立一行，然後才是宣告。

## 寫法

- enum 成員一律寫明整數值，最後一個成員後面也要逗號。
- 魔術數字改成 `const`；不能 `const` 才用 `readonly`。
- `var` 只在型別一看就知道時用（`new X()`、`GetComponent<T>()`）；`int`／`float`／`bool` 不用 `var`；回傳型別不明的呼叫不用 `var`。
- 集合：輸入參數用最嚴格的型別（`IReadOnlyList<T>`、`IEnumerable<T>`）；回傳不轉移所有權用 `IReadOnlyList<T>`；轉移所有權回傳 `IList<T>` 的複本；固定大小用陣列。
- 屬性：唯讀單行用 `=>`；需存取控制用 `{ get; private set; }`；有邏輯才用完整 get／set。
- 預設用 class；只有小型、值語意、短命的資料才用 struct。
- 委派一律 `OnX?.Invoke(...)`，不要先判 null 再呼叫。
- 字串用插值 `$"..."`；多次串接用 `StringBuilder`。
- `out` 放參數最後，配合 `TryGet` 命名；`ref` 只在必須改呼叫端變數時用。
- 多個同型別參數的呼叫用具名引數；參數很多就包成設定物件；物件初始器只用在純資料類別。
- 迭代中移除元素用 `RemoveAll` 或另建新清單，不在 `foreach` 裡移除。
- LINQ 用方法語法，鏈短一點，複雜的改 `foreach`；不要在 `ForEach` 裡塞多行 lambda。
- 擴充方法只用在改不了的型別上。

## public 方法參數驗證

每個 public 方法開頭先驗證參數：參考型別判 `null`，數值判範圍，字串用 `string.IsNullOrEmpty`，集合判 `Count == 0`。不合格就 `Debug.LogError("[方法名] 說明，value: {value}")` 然後 `return`；有框架 Logger 就用框架的。只被驗證過的 public 方法呼叫的 private 方法可以不驗。
