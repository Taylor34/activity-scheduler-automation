# 共用變數定義

以下變數供所有文件格式 skill 共用，確保跨格式輸出時資訊一致。

## 公司資訊

| 變數 | 值 | 說明 |
|------|-----|------|
| `{{COMPANY_NAME}}` | Example Studio | 公司名稱 |
| `{{COMPANY_NAME_ZH}}` | 範例工作室 | 公司中文名稱 |

## 文件 Metadata 預設值

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `{{AUTHOR}}` | （依使用者提供） | 文件作者 |
| `{{VERSION}}` | 1.0.0 | 初版版本號 |
| `{{DATE}}` | （產出當天日期） | 格式：YYYY-MM-DD |
| `{{YEAR}}` | （產出當年） | 用於頁尾版權宣告 |
| `{{STATUS}}` | 草稿 | 文件狀態：草稿 / 審核中 / 定稿 |

## 頁尾文字

| 格式 | 頁尾內容 |
|------|----------|
| HTML | `Example Studio © {{YEAR}} — 本文件由 AI 協助產出` |
| Markdown | `*Example Studio © {{YEAR}} — 本文件由 AI 協助產出*` |

## 語言設定

| 項目 | 值 |
|------|-----|
| 文件語言 | 繁體中文 (zh-TW) |
| HTML lang 屬性 | `zh-TW` |
| 主要字體 | Microsoft JhengHei |
| Fallback 字體 | Segoe UI, sans-serif |
| 程式碼字體 | Courier New, monospace |
