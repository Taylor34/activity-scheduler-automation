---
name: bluestacks-adb
description: "BlueStacks 5 模擬器 ADB 自動化。當使用者要在 BlueStacks（或其他 Android 模擬器）上透過 ADB 安裝/反安裝 APK、啟動 app、以截圖與座標點擊操控畫面、在 app 內註冊或登入、或自動化測試 app 流程時觸發。例如「在 BlueStacks 安裝這個 apk」「用模擬器測試登入流程」「幫我在模擬器註冊帳號」「操控 BlueStacks 點某個按鈕」「模擬器連不上 / adb error: closed」。"
---

# BlueStacks 5 ADB 自動化

透過 ADB 驅動 BlueStacks 5，完成 **APK 安裝 → app 啟動 → 畫面觀察 → UI 操作（點擊/輸入/註冊/登入）** 的自動化。本 skill 為程序式指南，依實際情況執行；環境相關的路徑與踩雷細節見 [references/environment.md](references/environment.md) 與 [references/troubleshooting.md](references/troubleshooting.md)。

> **平台：** 以 Windows + PowerShell 為主。ADB 指令流程本身跨平台，僅可執行檔路徑、`bluestacks.conf` 位置因平台而異。範例中的絕對路徑會因機器不同需調整——**優先自動偵測**，見下方各步驟。

---

## 核心原則

1. **一切透過 ADB**：安裝、啟動、點擊、輸入、截圖、讀取畫面狀態全走 adb。不依賴 BlueStacks GUI 手動操作。
2. **看得到才點得到**：BlueStacks 畫面用 `screencap` 截圖後**用 Read 工具實際看圖**再決定座標；不要盲點。每個關鍵步驟後都截圖驗證。
3. **原生元件優先用 uiautomator，遊戲畫面退回視覺座標**：Unity/Unreal 遊戲主體是單一 SurfaceView，`uiautomator dump` 抓不到內部按鈕 → 用截圖視覺座標 `input tap`。但許多登入/註冊 SDK 是**原生 View**，`uiautomator dump` 可讀到 `resource-id` 與精確 `bounds`，優先採用。
4. **狀態變更要告知**：修改 `bluestacks.conf`、重啟實例、反安裝 app 前，先向使用者說明；能備份就備份，收尾時主動詢問是否還原。

---

## 步驟 1：定位環境與建立 ADB 連線（最關鍵）

> ⚠️ **頭號踩雷：`error: closed`。** `adb connect` 成功、`adb devices` 顯示 `device`，但所有 `shell`/`install` 都回 `error: closed` ——**九成是 BlueStacks 的 ADB 存取被關閉**（`bst.enable_adb_access="0"`）。詳見 [troubleshooting.md](references/troubleshooting.md)。**先解決連線再往下做。**

### 1a. 找到 adb、BlueStacks 與設定檔

- **adb 可執行檔**：優先用**較新版本**（1.0.41）。BlueStacks 內建的 `HD-Adb.exe` 版本很舊（1.0.36），雖然不是 `error: closed` 主因，但新版較穩。
  - 搜尋順序：系統 PATH 的 `adb` → Unity Android SDK（`C:\Program Files\Unity\Hub\Editor\<版本>\Editor\Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb.exe`）→ Android SDK platform-tools → 最後才用 `C:\Program Files\BlueStacks_nxt\HD-Adb.exe`。
  - 用 Glob 找：`**/platform-tools/adb.exe`。`adb version` 確認版本。
- **BlueStacks 播放器**：`C:\Program Files\BlueStacks_nxt\HD-Player.exe`
- **設定檔**：`C:\ProgramData\BlueStacks_nxt\bluestacks.conf`
- **aapt（解析 APK 用）**：`C:\Program Files\BlueStacks_nxt\HD-Aapt.exe`

### 1b. 從 conf 讀出實例名、adb 埠、ADB 開關

從 `bluestacks.conf` 抓這三個 key（`Select-String`）：
- `bst.instance.<Name>.adb_port`（常見實例名 `Pie64` = Android 9；`Nougat64` 等；埠常為 `5555`）
- `bst.enable_adb_access`（**必須為 `"1"`**）

### 1c. 若 ADB 存取被關閉 → 啟用它（會重啟實例）

若 `bst.enable_adb_access="0"`：**先告知使用者**「需啟用 BlueStacks 的 ADB 存取並重啟模擬器實例」，然後：

1. 關閉實例（先關再改，避免 BlueStacks 結束時覆寫 conf）：停止 `HD-Player` 進程。
2. 備份 conf：複製成 `bluestacks.conf.bak_claude`。
3. 將 `bst.enable_adb_access="0"` 改為 `"1"`（精準字串取代，UTF-8 無 BOM 寫回）。
4. 重新啟動實例：`HD-Player.exe --instance <Name>`。
5. **收尾時**（步驟 5）主動詢問使用者是否要改回 `"0"`。

### 1d. 連線並等待開機 + shell 穩定

```powershell
$adb = "<步驟1a 找到的 adb>"
$dev = "127.0.0.1:5555"          # 與埠一致
& $adb start-server | Out-Null
& $adb connect 127.0.0.1:5555
# 輪詢直到 shell 能穩定回應且開機完成
#   echo READY 連續成功 3 次 且 getprop sys.boot_completed = 1
```

- 裝置常同時以 `emulator-5554` 與 `127.0.0.1:5555` 出現（同一 adbd）。**指令一律加 `-s 127.0.0.1:5555`** 指定單一目標，避免「more than one device」。
- 驗證：`adb -s $dev shell id` 應回 `uid=2000(shell)...`。回 `error: closed` 就回到 1c 檢查 `enable_adb_access`。

---

## 步驟 2：APK 與 app 操作

### 2a. 解析 APK（取得 package name 與啟動 Activity）

app「叫什麼」通常指 **label**，但操作要用 **package name**。用 aapt 從 APK 解析（比在裝置上用模糊字串搜尋可靠）：

```powershell
& "C:\Program Files\BlueStacks_nxt\HD-Aapt.exe" dump badging "<apk路徑>" |
  Select-String -Pattern "^package:|launchable-activity:|application-label:"
```

取得 `package name='...'`、`launchable-activity name='...'`、label。後續反安裝/啟動都以此為準。

### 2b. 查詢是否已安裝 / 反安裝

```powershell
& $adb -s $dev shell pm list packages <package>      # 有輸出=已安裝
& $adb -s $dev uninstall <package>                   # 反安裝
```

- **反安裝前務必向使用者確認**（破壞性）。若使用者已手動移除，跳過即可。

### 2c. 安裝 APK

```powershell
& $adb -s $dev install -r -g "<apk路徑>"             # -r 覆蓋安裝, -g 直接授予執行期權限
```

- 成功回 `Success`。大型 APK（數百 MB～GB）需數十秒～數分鐘，設足夠 timeout。
- 常見失敗碼：`INSTALL_FAILED_UPDATE_INCOMPATIBLE`（簽章不符，需先反安裝舊版）、`INSTALL_FAILED_INSUFFICIENT_STORAGE`、`INSTALL_FAILED_ALREADY_EXISTS`（未帶 `-r`）。

### 2d. 啟動 app

```powershell
& $adb -s $dev shell am start -n <package>/<launchable-activity>
```

- 驗證是否到前景：`adb -s $dev shell dumpsys activity activities | Select-String "mResumedActivity"`。

---

## 步驟 3：畫面觀察與 UI 自動化

### 3a. 截圖並實際看圖

```powershell
& $adb -s $dev exec-out screencap -p > "<scratchpad>\shot.png"
```
接著**用 Read 工具讀取該 PNG**，看清當前畫面與元件位置再決定操作。**每個關鍵動作後都截圖確認**（點擊是否生效、是否跳出對話框/Toast、是否換頁）。

### 3b. 座標空間（重要）

`wm size` 可能報實體 `1600x900`（橫式），但**直式 app 下 `screencap` 與 `input tap` 都用旋轉後的座標（如 `900x1600`），且與截圖像素 1:1 對應**。→ **直接拿截圖上的像素座標當 `input tap` 座標即可**，先小範圍驗證再繼續。

### 3c. 點擊 / 輸入 / 按鍵

```powershell
& $adb -s $dev shell input tap <x> <y>
& $adb -s $dev shell input text "文字內容"          # 僅 ASCII；空白用 %s 或改用逐字/剪貼簿
& $adb -s $dev shell input keyevent 111             # 111=ESC(收鍵盤), 66=Enter, 67=DEL, KEYCODE_MOVE_END
```
- 清空輸入框：聚焦後 `KEYCODE_MOVE_END` + 連續 `KEYCODE_DEL`；或點欄位內建的「X 清除」鈕。
- 非 ASCII / 中文輸入 `input text` 不可靠，需要時改用 ADBKeyBoard IME 或剪貼簿方案（見 troubleshooting）。

### 3d. 原生元件：用 uiautomator 精準定位

```powershell
& $adb -s $dev shell uiautomator dump /sdcard/ui.xml
& $adb -s $dev shell cat /sdcard/ui.xml
```
- XML 含 `text` / `resource-id` / `bounds="[x1,y1][x2,y2]"` / `enabled` / `password`。取 bounds 中心點當 tap 座標，比視覺估點精準。
- 可讀 `enabled="true/false"` 判斷按鈕是否可點、讀 `text` 驗證欄位內容。
- **dump 為空或只有一個 SurfaceView** → 是遊戲畫面，退回 3a 的視覺座標。

### 3e. 捕捉 Toast 提示（轉瞬即逝的錯誤訊息）

Toast（如「密碼須6-20位」）只顯示 2～3 秒，一般截圖常錯過。兩招：
1. **點擊後 <1 秒內**立即 `screencap`。
2. **靠 logcat 佐證**：
   ```powershell
   & $adb -s $dev logcat -c                    # 動作前清空
   # ...執行點擊...
   & $adb -s $dev logcat -d | Select-String -Pattern "Toast|error|fail|密碼|success|regist|login"
   ```
   `NotificationService: Toast already killed. pkg=<package>` 可證明有彈過 Toast；許多 app 自家 tag 也會印結果（例如註冊回傳 JSON、`is_login=true`）。

---

## 步驟 4：常見流程 — 在 app 內註冊 / 登入

一般節奏（每步截圖驗證）：

1. 啟動後可能有**資源更新/下載對話框** → 依需求點「下載/確定」，輪詢等待完成（看進度條文字或 app log）。
2. 進到**登入頁** → 找「註冊」入口（多為文字連結）。
3. **註冊頁**填入帳號、密碼：先 uiautomator dump 取欄位 bounds → tap 欄位 → `input text`。
4. **注意欄位驗證規則**（如「6-20 位」）：若使用者給的值不符（例如密碼太短），**不要擅自替換**——用 AskUserQuestion 請使用者選一個符合規則的值（可先實測：填入後看「送出鈕 `enabled`」或送出後的 Toast 來確認規則）。
5. 送出後用 3e 判定成功/失敗；成功常會自動登入並轉頁（activity 改變、出現「切換帳號」等已登入元素）。
6. 驗證「登入成功」以**畫面事實 + log**為準，別只憑點了按鈕就宣稱成功。

> 具體實例（PROJA《範例遊戲》：資源下載 → 6-20 碼密碼規則 → 註冊即自動登入 → 進角色創建）見 [references/example-proja-register-login.md](references/example-proja-register-login.md)。

---

## 步驟 5：收尾

- 回報實際結果：哪幾步成功、卡在哪、關鍵畫面（附截圖路徑）。**如實呈現**，失敗就說失敗。
- 若步驟 1c 曾改過 `enable_adb_access`：**主動詢問**使用者要保留（利於後續自動化）還是還原為 `"0"`（可用備份還原）。
- 清理 `/sdcard/ui*.xml` 等暫存（可選）。
- 需要主動通知使用者時，任務完成的回應本身即為通知（若環境裝有 cc-notifier 之類的 Stop hook，會在完成時彈桌面提示）。

---

## 疑難排解

見 [references/troubleshooting.md](references/troubleshooting.md)：`error: closed` 決策樹、多裝置/transport、adb 版本、座標偏移、中文輸入、Toast 捕捉、安裝失敗碼等。
