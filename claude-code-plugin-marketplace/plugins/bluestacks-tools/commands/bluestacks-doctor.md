---
description: BlueStacks/Android 模擬器 ADB 環境健檢與修復：先唯讀診斷，彙整報告與修復計畫，經你確認後才修復
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, AskUserQuestion, Skill
---

# BlueStacks ADB 環境健檢（Doctor）

檢查模擬器 + adb 連線環境並修復常見問題（adb 未安裝／過舊、adb server 衝突、`enable_adb_access` 關閉、實例未啟動等）。

請使用 bluestacks-doctor skill 執行，參數為 `bluestacks-tools:bluestacks-doctor`。

**固定節奏（務必遵守）：** 先跑完所有唯讀健檢 → 彙整成一份「診斷報告 + 修復計畫」→ **經使用者確認後**才執行修復 → 重新驗證。不邊查邊改；破壞性或連外動作（改 conf、重啟實例、`kill-server`、下載 adb）一律先說明、取得同意再做。

可選參數：`$ARGUMENTS`（例如指定實例名或 adb 路徑；未提供則自動偵測）。
