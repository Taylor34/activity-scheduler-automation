---
name: html-export
description: "HTML Dark Mode 文件輸出工具。依據標準化模板與 CSS 主題，產出或修改風格統一的 HTML 技術文件。"
---

# HTML Export

請依照以下步驟，產出或修改符合團隊標準的 dark mode HTML 文件。

## 步驟

### 1. 讀取樣式與規範

讀取以下參考文件的完整內容：

1. [html-dark-theme.css](references/html-dark-theme.css) — Dark mode CSS 主題（樣式的單一真相來源）
2. [html-template.html](references/html-template.html) — HTML sample template（內嵌 CSS 的完整範例）
3. [html-guidelines.md](references/html-guidelines.md) — 格式注意事項（code-block 結構、特殊字符轉義等）

### 2. 選擇工作流程

若使用者已說明要新建還是修改既有檔案，或你是在子代理裡執行，直接進入對應流程。否則用 AskUserQuestion 工具詢問：

- **question:** 「請選擇要執行的操作：」
- **header:** 「HTML 輸出」
- **options:**
  1. label: `產出新 HTML 文件`，description: `依據 dark mode 模板產出全新的 HTML 技術文件`
  2. label: `修改既有 HTML，統一格式`，description: `讀取既有 HTML 檔案，套用 dark mode CSS 主題與格式規範`

根據使用者的選擇，進入對應的流程。

---

### 流程 A：產出新 HTML 文件

#### A-1. 確認輸出需求

使用 AskUserQuestion 或接受使用者自由輸入，確認以下資訊：

- 文件標題
- 輸出檔案路徑與檔名
- 文件內容來源（使用者口述、既有文件轉換、或其他）

#### A-2. 依模板生成 HTML

以 `html-template.html` 為基礎結構，將 CSS 以 `<style>` 內嵌於 `<head>` 中。

替換模板中的 `{{PLACEHOLDER}}` 為實際內容：
- `{{DOCUMENT_TITLE}}` — 文件標題
- `{{VERSION}}` — 版本號
- `{{DATE}}` — 日期
- `{{AUTHOR}}` — 作者
- `{{YEAR}}` — 年份
- 各章節的 `{{SECTION_*}}` — 章節標題與內容

**目錄（TOC）：** 在 metadata 和 `<hr>` 之間，必須插入 `<nav class="toc">` 目錄區塊。每個 `<h2>` section 需加上 `id` 屬性，目錄中的 `<a href="#id">` 對應連結，讓讀者能快速跳轉到指定章節。

#### A-3. Code-block 特殊處理

產出程式碼區塊時，**必須**遵守以下規則（詳見 `html-guidelines.md`）：

1. 使用 `<div class="code-block"><pre>...</pre></div>` 結構
2. `<pre>` 標籤內的程式碼**不添加 HTML 縮排**
3. 不使用 `<code>` 標籤包圍多行程式碼
4. 特殊字符必須轉義：`<` → `&lt;`、`>` → `&gt;`、`&` → `&amp;`

正確範例：
```html
<div class="code-block">
<pre>public class Example
{
    public void Hello()
    {
        Console.WriteLine("Hello!");
    }
}</pre>
</div>
```

#### A-4. 輸出檔案

使用 Write 工具將生成的 HTML 寫入使用者指定的路徑。確認輸出的 HTML 是自包含的單一檔案（CSS 內嵌，不需額外檔案）。

---

### 流程 B：修改既有 HTML，統一格式

#### B-1. 讀取既有檔案

請使用者提供要修改的 HTML 檔案路徑，使用 Read 工具讀取完整內容。

#### B-2. 分析現有結構

檢查既有 HTML 是否符合規範，識別以下問題：

- CSS 樣式是否為 dark mode 主題（檢查背景色、文字色）
- code-block 結構是否使用 `.code-block > pre`（而非 `<code>` 包多行）
- 是否有未轉義的特殊字符
- 標題層級是否正確（h1 ~ h3 不跳級）
- 表格結構是否使用 `<thead>` + `<tbody>`

#### B-3. 套用統一格式

- 替換或注入 dark mode CSS（從 `html-dark-theme.css` 取得最新樣式，內嵌至 `<style>`）
- 修正不符合規範的 code-block 結構
- 補齊缺少的語義化標籤
- 設定 `<html lang="zh-TW">` 和 `<meta charset="UTF-8">`

#### B-4. 輸出修改後的檔案

使用 AskUserQuestion 詢問使用者要覆寫原檔案還是另存新檔，然後使用 Write 工具輸出。
