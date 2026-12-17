# HTML 文件輸出格式規範

本文件定義 HTML 文件輸出時的格式標準，確保團隊產出的 HTML 文件風格統一。

---

## 程式碼區塊格式標準

### 問題描述

HTML 預設會將多個空格、換行符號壓縮成單一空格，導致程式碼區塊的縮排和換行無法正確顯示。

### 正確的 HTML 標籤結構

程式碼區塊**必須**使用以下結構：

```html
<div class="code-block">
<pre>程式碼內容</pre>
</div>
```

### 注意事項

1. **不為程式碼段落添加 HTML 縮排** — `<pre>` 內的空格會被保留，多餘的縮排會破壞程式碼格式
2. **不要使用 `<code>` 標籤包圍多行程式碼** — 多行程式碼一律使用 `.code-block > pre` 結構
3. **不要讓 HTML 標記自動調整程式碼縮排** — 保持程式碼的原始格式
4. **特殊字符必須正確轉義**：
   - `<` → `&lt;`
   - `>` → `&gt;`
   - `&` → `&amp;`

### 關鍵 CSS 屬性

以下屬性已定義在 `html-dark-theme.css` 中，產出時自動套用：

| 屬性 | 值 | 用途 |
|------|-----|------|
| `white-space` | `pre` | 保留所有空格和換行，確保程式碼格式完整 |
| `line-height` | `1.8` | 增加行距提升可讀性 |
| `overflow-x` | `auto` | 過長程式碼顯示水平滾動條 |
| `font-family` | `'Courier New', monospace` | 等寬字體確保對齊正確 |

---

## 一般 HTML 格式規範

### 文件結構

- 使用 `<!DOCTYPE html>` 宣告
- `<html lang="zh-TW">` 設定語言
- CSS 以 `<style>` 內嵌於 `<head>` 中（交付時為自包含單一檔案）
- `<meta charset="UTF-8">` 確保中文正確顯示

### 語義化標籤

- 使用 `<h1>` ~ `<h3>` 表達標題層級，不跳級
- 表格使用 `<table>` + `<thead>` + `<tbody>` 結構
- 備註使用 `<div class="note">` 或 `<div class="warning">`
- 頁尾使用 `<div class="footer">`

### 字體與編碼

- 主要字體：Microsoft JhengHei（繁體中文環境）
- Fallback：Segoe UI, sans-serif
- 程式碼字體：Courier New, monospace
