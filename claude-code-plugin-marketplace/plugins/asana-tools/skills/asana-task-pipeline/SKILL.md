---
name: asana-task-pipeline
description: "Asana 任務自動化管線。串接任務處理（Handling）與驗證（Verification），一次跑完、中途不詢問用戶：Handling Agent 處理任務並留下 Asana 評論，Verification Agent 獨立從 Asana 驗證並留下報告，驗證不通過時 Handling Agent 修正一次後結束。兩個 Agent 之間無上下文傳遞，僅透過 Asana 評論通訊，確保驗證公平性。"
---

# Asana Task Pipeline

把 **Handling**（任務處理）與 **Verification**（任務驗證）串成一條管線，一次跑完，中途不詢問用戶。

## 流程

```
使用者指定任務
  │
  ├─ Step 1: 接收任務
  ├─ Step 2: Handler 處理        → 留 🤖 評論
  ├─ Step 3: Verifier 驗證       → 留 🔍 評論，結尾 RESULT 行
  ├─ Step 4: 讀 RESULT
  │    ├─ PASS → Step 6
  │    └─ FAIL → Step 5
  ├─ Step 5: Handler 修正（1 次）→ 留 🤖（修正）評論
  └─ Step 6: 輸出結果摘要，結束
```

## 設計原則

- **不詢問用戶**：從 Step 1 到 Step 6 不使用 AskUserQuestion，也不在結尾徵求回饋。兩個 Agent 以 pipeline 模式啟動，各自的阻斷點由它們的 skill 處理（見 `asana-task-handling`、`asana-task-verification` 的「執行模式」）。
- **上下文隔離**：Verifier 的啟動 prompt 只有模式與任務，不帶任何 Handler 的輸出。兩個 Agent 之間唯一的通訊管道是 Asana 評論。
- **狀態留在 Asana**：處理說明、驗證報告、修正說明都寫成署名評論（🤖／🔍／🤖（修正））。所有 Agent 共用同一個 Asana 帳號，署名是分辨來源的依據。
- **修正不重驗**：修正只做一次，做完就結束，這次執行內不會再驗證修正後的內容。結果必須明寫「未經驗證」，不可寫成已通過。
- **循序執行**：各步驟依序進行，不平行啟動 Agent。

## 執行步驟

### Step 1：接收任務

取得使用者指定的 Asana 任務名稱或 ID。

### Step 2：Handler 處理

```
Agent(
  subagent_type: "asana-tools:asana-task-handler",
  description: "Handling Asana task",
  prompt: <下方內容>
)
```

```
模式：pipeline
任務：{任務名稱或 ID}
```

Handler 失敗時不啟動 Verifier，直接到 Step 6，結果為「處理失敗」。

### Step 3：Verifier 驗證

```
Agent(
  subagent_type: "asana-tools:asana-task-verifier",
  description: "Verifying Asana task",
  prompt: <下方內容>
)
```

```
模式：pipeline
任務：{任務名稱或 ID}
```

prompt 只放這兩行。不要補充 Handler 做了什麼、改了哪些檔案或任何摘要，Verifier 必須自己從 Asana 推導。

保留 Verifier 回傳的報告全文，供 Step 4 與 Step 6 使用。

### Step 4：讀 RESULT

看驗證報告最後的 `RESULT:` 行。Verifier 的回覆裡找不到時，先用 `get_task` 讀任務上最新一則署名「🔍 我是 Verification Agent」的評論，以評論裡的 `RESULT:` 行為準：

| RESULT | 下一步 |
|--------|--------|
| `PASS` | Step 6，結果為「驗證通過」。報告中的 ⚠️ 項目不觸發修正，留給人確認。 |
| `FAIL` | Step 5 |
| 回覆與評論都沒有這一行，或 Verifier 失敗 | Step 6，結果為「驗證失敗」。不要自己從報告內文猜測通過與否。 |

### Step 5：Handler 修正（1 次）

```
Agent(
  subagent_type: "asana-tools:asana-task-handler",
  description: "Fixing Asana task issues",
  prompt: <下方內容>
)
```

```
模式：pipeline
工作：修正
任務：{任務名稱或 ID}
```

Handler 會自己從最新的 🔍 評論讀取 ❌ 項目，不需要在 prompt 裡轉述失敗項。

修正完成後到 Step 6，結果為「已修正，未經驗證」；Handler 失敗則結果為「修正失敗」。不論哪一種都不再啟動 Verifier，也不做第二次修正。

### Step 6：輸出結果摘要

依實際走過的步驟輸出，沒發生的區塊整段省略：

```
【管線執行結束】結果：{驗證通過 / 已修正，未經驗證 / 修正失敗 / 處理失敗 / 驗證失敗}

1. 任務處理：{✅ 已完成 / ❌ 失敗}
2. 任務驗證：{✅ PASS / ❌ FAIL / ❌ 未完成}
3. 修正：{✅ 已完成（未經驗證） / ❌ 失敗}

【驗證報告】
{Verifier 回傳的報告全文}

【修正說明】
{Handler 回報的修正內容}

【錯誤】
{失敗的 Agent 與錯誤訊息}
```

| 結果 | 條件 | 顯示的區塊 |
|------|------|-----------|
| 驗證通過 | RESULT 為 PASS | 第 1、2 行、驗證報告 |
| 已修正，未經驗證 | RESULT 為 FAIL，修正完成 | 第 1～3 行、驗證報告、修正說明 |
| 修正失敗 | RESULT 為 FAIL，Handler 修正失敗 | 第 1～3 行、驗證報告、錯誤 |
| 處理失敗 | Step 2 的 Handler 失敗 | 第 1 行、錯誤 |
| 驗證失敗 | Verifier 失敗或報告沒有 RESULT 行 | 第 1、2 行、錯誤（有報告就一併附上） |

結果為「已修正，未經驗證」時，在摘要最後加一句：修正後的內容尚未驗證，需要確認時請另外執行驗證。

輸出摘要後管線結束，不詢問用戶是否有回饋，也不等待回覆。
