---
name: check-style
description: "Unity C# Coding Style 檢查工具。手動觸發時，互動式選擇掃描範圍，對照團隊 coding style 規範檢查 .cs 檔案是否合規。寫程式時的即時規範由 csharp-coding-style 技能負責。"
---

# Check Coding Style

請依照以下步驟，透過互動式引導讓使用者選擇掃描範圍，檢查 .cs 檔案是否符合 coding style 規範。

## 步驟

### 1. 讀取 Coding Style 規則

讀取以下兩份參考文件的完整內容，作為本次檢查的規則依據：

1. [CodingStyleGuide.md](references/CodingStyleGuide.md) — 團隊 coding style 規範（命名、格式、最佳實踐等）
2. [.editorconfig](references/.editorconfig) — 編輯器格式設定（縮排、空白、換行等）

兩份文件的規則同時生效。如有衝突，以 CodingStyleGuide.md 為準。

### 2. 選擇掃描模式

使用 AskUserQuestion 工具詢問使用者要掃描的範圍：

- **question:** 「請選擇要掃描的範圍：」
- **header:** 「掃描模式」
- **options:**
  1. label: `指定檔案或資料夾`，description: `輸入路徑，掃描特定 .cs 檔案或整個資料夾`
  2. label: `Git 變更`，description: `掃描 git diff 中變更的 .cs 檔案`
  3. label: `全專案掃描`，description: `掃描專案中所有 .cs 檔案`

根據使用者的選擇，進入對應的子步驟。

### 3. 依模式取得檔案內容

#### 模式 A：指定檔案或資料夾

請使用者輸入要掃描的檔案或資料夾路徑（可用 AskUserQuestion 詢問，或接受使用者自由輸入）。

- 如果是單一 .cs 檔案，讀取該檔案的完整內容。
- 如果是資料夾，使用 Glob 搜尋該資料夾下所有 .cs 檔案，讀取每個檔案的完整內容。
- 如果找不到任何 .cs 檔案，告知使用者「指定路徑下沒有找到 .cs 檔案」，然後結束。

#### 模式 B：Git 變更

使用 AskUserQuestion 工具詢問 Git 變更的子模式：

- **question:** 「請選擇 Git 變更的範圍：」
- **header:** 「Git 模式」
- **options:**
  1. label: `工作區變更`，description: `掃描 staged + unstaged 的所有變更`
  2. label: `最近 N 個 commit`，description: `掃描最近指定數量的 commit 變更`
  3. label: `指定 commit 範圍`，description: `輸入起始與結束 commit hash`
  4. label: `與指定分支比較`，description: `與另一個分支的差異比較`

根據子模式取得 diff 內容：

- **工作區變更：** 使用 `git diff --name-only` 和 `git diff --cached --name-only` 找出變更的 .cs 檔案，再用 `git diff` 和 `git diff --cached` 取得 diff 內容。
- **最近 N 個 commit：** 追問使用者要查看幾個 commit（預設 1），使用 `git diff HEAD~N --name-only` 找出變更的 .cs 檔案，再用 `git diff HEAD~N` 取得 diff 內容。
- **指定 commit 範圍：** 追問使用者輸入起始和結束 commit hash，使用 `git diff <start>..<end> --name-only` 找出變更的 .cs 檔案，再用 `git diff <start>..<end>` 取得 diff 內容。
- **與指定分支比較：** 追問使用者輸入要比較的分支名稱，使用 `git diff <branch>...HEAD --name-only` 找出變更的 .cs 檔案，再用 `git diff <branch>...HEAD` 取得 diff 內容。

如果沒有任何變更的 .cs 檔案，告知使用者「目前沒有變更的 .cs 檔案需要檢查」，然後結束。

Git 模式只檢查 diff 中變更的部分（新增和修改的行），不掃描整個檔案。

#### 模式 C：全專案掃描

使用 Glob 搜尋專案中所有 .cs 檔案（排除常見的非專案目錄如 Library、Temp、obj 等），讀取每個檔案的完整內容。

如果找不到任何 .cs 檔案，告知使用者「專案中沒有找到 .cs 檔案」，然後結束。

### 4. 逐條比對規則

將取得的檔案內容（完整內容或 diff），對照步驟 1 讀取到的 coding style 規則逐條比對。

### 5. 輸出檢查結果

對每個檔案輸出檢查結果，格式如下：

**合規項目：**
- ✅ 簡短說明符合的規則

**不合規項目：**
- ❌ **違反規則：** 指出違反哪條規則
  - **檔案位置：** 檔案名稱與相關程式碼片段
  - **建議修正：** 具體的修正方式

### 6. 詢問是否自動修正

如果有任何不合規的項目，在最後詢問使用者：「是否要自動修正以上不合規的部分？」
