# 實例：PROJA《範例遊戲》安裝→註冊→登入（2026-07 實測）

一次完整的 end-to-end 跑通紀錄，作為流程樣板。

## 目標

- APK：`proja_App-v1.0.2-...apk`（約 1 GB）
- package：`com.example.proja.app`（label `proja_App`）
- 啟動 Activity：`com.example.launcher.LauncherMainActivity`
- 目標：安裝、啟動、註冊帳號、登入

## 關鍵節點

1. **環境**：初次連線全 `error: closed`。根因是 `bst.enable_adb_access="0"`；改 `"1"` + 重啟 `Pie64` 後 shell 恢復（`id` 回 `uid=2000(shell)`）。→ 這是最花時間的一關。
2. **解析 APK**：`HD-Aapt.exe dump badging` 取得 package / launchable-activity / label。
3. **安裝**：`adb install -r -g "<apk>"` → `Success`（1GB 約 70 秒）。
4. **啟動**：`am start -n com.example.proja.app/com.example.launcher.LauncherMainActivity`。
5. **資源更新對話框**：「發現資源更新(338.92 MB)，是否下載?」→ 視覺座標點「下載」→ 輪詢進度條至「遊戲進入中…」。
6. **登入頁（原生 View）**：uiautomator dump 讀得到 `resource-id`（`com.example.proja.app:id/...`）與 bounds → 精準定位。點「沒有賬號？註冊」。
7. **註冊頁欄位規則**：帳號、密碼皆標「6-20 位」。
   - 送出鈕 `btn_register` 一開始 `enabled="false"`；兩欄非空後轉 `true`（客戶端未嚴格擋長度）。
   - 但**送出**時伺服器/驗證擋下短密碼：Toast「密碼須6-20位」（用 <1s 截圖 + logcat `Toast already killed` 佐證）。
   - 原需求密碼 `1234`（4 碼）不符 → 經使用者確認改 `123456`。**規則衝突時請使用者定奪，不自行替換。**
8. **註冊成功**：logcat `[RegisterFragment]register:{"result":true}` → `register ok` → `LauncherBridge: loginComplete is_login=true` → 轉 `AccountResultActivity`（顯示帳密、提示截圖保存）。**註冊即自動登入。**
9. **進入遊戲**：點「確定」→ 回 `LauncherMainActivity`（主入口，有「切換帳號」=已登入）→ 點「開始遊戲」→ 進入新帳號的「形象選擇」（角色創建）。

## 得到的可複用規律

- 遊戲 SDK 的登入/註冊多為**原生 View**（可 uiautomator），但遊戲主體是 **SurfaceView**（只能視覺座標）。同一 app 兩種並存。
- **欄位驗證**：先看送出鈕 `enabled` 變化探規則；真正的規則以送出後 Toast 為準。
- **「登入成功」判定**：以 activity 轉頁 + 已登入元素（如「切換帳號」）+ log（`is_login=true`）三者佐證，不只憑點了按鈕。
- 直式座標空間 `900x1600`，與截圖像素一致。
