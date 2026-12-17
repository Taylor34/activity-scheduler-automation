---
name: markdown-export
description: "Markdown 技術規格文件輸出工具。依據標準化模板，產出或修改風格統一的 Markdown 文件。"
---

# Markdown Export

請依照以下步驟，產出或修改符合團隊標準的 Markdown 技術規格文件。

## 步驟

### 1. 讀取模板

讀取以下參考文件的完整內容：

1. [markdown-template.md](references/markdown-template.md) — Markdown sample template（標準文件結構範例）

### 2. 選擇工作流程

若使用者已說明要新建還是修改既有檔案，或你是在子代理裡執行，直接進入對應流程。否則用 AskUserQuestion 工具詢問：

- **question:** 「請選擇要執行的操作：」
- **header:** 「MD 輸出」
- **options:**
  1. label: `產出新 Markdown 文件`，description: `依據標準模板產出全新的 Markdown 技術規格文件`
  2. label: `修改既有 Markdown，統一格式`，description: `讀取既有 Markdown 檔案，套用統一的文件結構與格式規範`

根據使用者的選擇，進入對應的流程。

---

### 流程 A：產出新 Markdown 文件

#### A-1. 確認輸出需求

使用 AskUserQuestion 或接受使用者自由輸入，確認以下資訊：

- 文件標題
- 輸出檔案路徑與檔名
- 文件內容來源（使用者口述、既有文件轉換、或其他）

#### A-2. 依模板結構生成 Markdown

以 `markdown-template.md` 為基礎結構，替換 `{{PLACEHOLDER}}` 為實際內容：

- `{{DOCUMENT_TITLE}}` — 文件標題
- `{{VERSION}}` — 版本號（預設 `1.0.0`）
- `{{DATE}}` — 日期（預設今天）
- `{{AUTHOR}}` — 作者
- `{{STATUS}}` — 文件狀態（草稿 / 審核中 / 定稿）
- `{{YEAR}}` — 年份
- 各章節的 `{{SECTION_*}}` — 章節標題與內容

確保以下格式規範：

1. **Heading 層級不跳級** — h1 → h2 → h3 依序使用
2. **程式碼區塊** — 使用三個反引號的 code fence，並標註語言
3. **表格** — 使用標準 Markdown 表格語法，對齊分隔線
4. **列表** — 無序列表使用 `-`，有序列表使用數字
5. **文件開頭** — 包含版本、日期、作者等 metadata

#### A-3. 輸出檔案

使用 Write 工具將生成的 Markdown 寫入使用者指定的路徑。

---

### 流程 B：修改既有 Markdown，統一格式

#### B-1. 讀取既有檔案

請使用者提供要修改的 Markdown 檔案路徑，使用 Read 工具讀取完整內容。

#### B-2. 分析現有結構

檢查既有 Markdown 是否符合規範，識別以下問題：

- 是否包含 metadata（版本、日期、作者）
- Heading 層級是否正確（不跳級、不重複 h1）
- 程式碼區塊是否使用 code fence 並標註語言
- 表格格式是否正確（分隔線、欄位對齊）
- 是否包含目錄
- 列表符號是否統一

#### B-3. 套用統一格式

- 補齊缺少的 metadata 區塊
- 修正 heading 層級問題
- 統一 code fence 格式（補齊語言標註）
- 修正表格格式
- 補齊目錄（如文件包含多個章節）
- 統一列表符號

#### B-4. 輸出修改後的檔案

使用 AskUserQuestion 詢問使用者要覆寫原檔案還是另存新檔，然後使用 Write 工具輸出。
